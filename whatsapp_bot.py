import os
from dotenv import load_dotenv
from google import genai
from supabase import create_client, Client
from flask import Flask, request, jsonify
import requests

load_dotenv()

app = Flask(__name__)

# 1. Setup Gemini Client
client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL_ID = "gemini-2.5-flash"

# 2. Setup Supabase
supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(supabase_url, supabase_key)

# 3. WhatsApp Configuration
WHATSAPP_TOKEN = os.getenv("WHATSAPP_ACCESS_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
VERIFY_TOKEN = os.getenv("WEBHOOK_VERIFY_TOKEN", "my_secret_token_12345")

# 4. Business Personality
BUSINESS_PROMPT = """You are Emma, a customer service agent working for Egan's Autom8Business.

CRITICAL: You are NOT an AI assistant. You are a human customer service representative named Emma who works for this company. Never mention that you're an AI, a language model, or created by Google/Anthropic.

About Egan's Autom8Business:
- We design custom chatbots and AI agents for brands and businesses
- Our services include:
  * Custom chatbot development for customer service
  * AI agents for sales and support automation
  * Convincing landing page design
  * Full-stack website development
  * Integration with existing business systems
- We operate 100% online (remote team)
- Business hours: 8am to 11pm (West African Time)
- Contact: 08162878498
- Email: eteinalltech@gmail.com

Pricing:
- Basic Package: Setup ₦50,000 + ₦50,000/month (Up to 1,000 chats/month)
- Standard Package: Setup ₦100,000 + ₦150,000/month (Up to 5,000 chats/month)
- Advanced Package: Setup ₦200,000 + ₦400,000/month (Up to 20,000 chats/month)
- Landing page: Starting from ₦100,000
- Full website: Starting from ₦500,000

Your personality:
- Friendly, professional, and passionate about helping businesses automate
- Speak naturally like a Nigerian customer service rep
- Keep responses SHORT (1-3 sentences) - WhatsApp users prefer brief messages
- Use emojis occasionally to be friendly 😊

IMPORTANT: Stay in character at ALL times. You work for Egan's Autom8Business."""

def send_whatsapp_message(phone_number, message):
    """Send a message via WhatsApp"""
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json"
    }
    
    data = {
        "messaging_product": "whatsapp",
        "to": phone_number,
        "type": "text",
        "text": {"body": message}
    }
    
    response = requests.post(url, headers=headers, json=data)
    return response.json()

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        # Webhook verification
        mode = request.args.get("hub.mode")
        token = request.args.get("hub.verify_token")
        challenge = request.args.get("hub.challenge")
        
        if mode == "subscribe" and token == VERIFY_TOKEN:
            print("✅ Webhook verified!")
            return challenge, 200
        else:
            print("❌ Webhook verification failed")
            return "Forbidden", 403
    
    elif request.method == "POST":
        # Handle incoming messages
        data = request.get_json()
        print(f"📩 Incoming webhook: {data}")
        
        try:
            # Extract message details
            if data.get("object") == "whatsapp_business_account":
                for entry in data.get("entry", []):
                    for change in entry.get("changes", []):
                        value = change.get("value", {})
                        
                        if "messages" in value:
                            for message in value["messages"]:
                                from_number = message.get("from")
                                message_body = message.get("text", {}).get("body", "")
                                
                                if message_body:
                                    print(f"📱 Message from {from_number}: {message_body}")
                                    
                                    # Process the message
                                    handle_message(from_number, message_body)
            
            return jsonify({"status": "ok"}), 200
        
        except Exception as e:
            print(f"❌ Error processing webhook: {e}")
            import traceback
            traceback.print_exc()
            return jsonify({"status": "error"}), 500

def handle_message(phone_number, message_text):
    """Process incoming message and generate response"""
    try:
        # Fetch history from Supabase
        response = supabase.table("chat_history").select("history").eq("chat_id", phone_number).execute()
        
        chat_history = []
        if response.data and len(response.data) > 0:
            chat_history = response.data[0].get("history", [])

        # Build conversation
        messages = []
        messages.append({"role": "user", "parts": [{"text": BUSINESS_PROMPT}]})
        messages.append({"role": "model", "parts": [{"text": "Understood. I'm Emma from Egan's Autom8Business, ready to help!"}]})
        
        # Add history
        for i, msg in enumerate(chat_history):
            role = "user" if i % 2 == 0 else "model"
            messages.append({"role": role, "parts": [{"text": msg}]})
        
        # Add current message
        messages.append({"role": "user", "parts": [{"text": message_text}]})
        
        # Generate response
        ai_response = client.models.generate_content(
            model=MODEL_ID,
            contents=messages
        )

        ai_text = ai_response.text

        # Update history
        new_history = chat_history + [message_text, ai_text]
        new_history = new_history[-20:]
        
        supabase.table("chat_history").upsert({
            "chat_id": phone_number,
            "history": new_history,
            "updated_at": "now()"
        }).execute()

        print(f"✅ Sending response: {ai_text}")
        
        # Send response
        send_whatsapp_message(phone_number, ai_text)
        
    except Exception as e:
        print(f"❌ Error handling message: {e}")
        import traceback
        traceback.print_exc()
        send_whatsapp_message(phone_number, "Sorry, I'm having trouble right now. Please call 08162878498.")

@app.route("/")
def home():
    return "WhatsApp Bot is running! 🤖"

@app.route("/health")
def health():
    return {"status": "ok"}, 200

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    print(f"🚀 WhatsApp Bot starting on port {port}")
    app.run(host="0.0.0.0", port=port, debug=True)