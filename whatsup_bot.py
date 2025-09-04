# whatsapp_bot.py

import os
from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
from apscheduler.schedulers.background import BackgroundScheduler
import re
import atexit

# --- Configuration & Setup ---

# Twilio credentials (best practice is to use environment variables for security)
ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_NUMBER = 'whatsapp:+14155238886'  # Replace with your Twilio WhatsApp number

# Initialize Twilio client
client = Client(ACCOUNT_SID, AUTH_TOKEN)

# Initialize Flask app
app = Flask(__name__)

# In-memory data store for demonstration purposes.
# For a production bot, this should be replaced with a persistent database like SQLite, PostgreSQL, or Firestore.
# This dictionary maps user numbers to their schedule data.
user_schedules = {}

# Initialize the scheduler
scheduler = BackgroundScheduler()

# --- Core Bot Logic ---

def send_reminder(user_number, schedule_text):
    """
    Sends a WhatsApp message reminder to a user.
    """
    try:
        client.messages.create(
            from_=TWILIO_NUMBER,
            body=f"⏰ Daily Reminder: It's time for '{schedule_text}'.",
            to=user_number
        )
        print(f"Reminder sent to {user_number} for schedule: {schedule_text}")
    except Exception as e:
        print(f"Error sending message to {user_number}: {e}")

def parse_schedule(text):
    """
    Parses the incoming text to extract the task and time.
    Returns a tuple of (task, time) or (None, None) if parsing fails.
    Expected format: 'schedule: my task at HH:MM'
    """
    match = re.search(r'schedule: (.+) at (\d{1,2}:\d{2})', text, re.IGNORECASE)
    if match:
        task = match.group(1).strip()
        time = match.group(2).strip()
        return task, time
    return None, None

@app.route('/webhook', methods=['POST'])
def webhook():
    """
    Handles incoming messages from the Twilio WhatsApp webhook.
    """
    response = MessagingResponse()
    incoming_message = request.form['Body'].strip()
    from_number = request.form['From']

    print(f"Received message from {from_number}: {incoming_message}")

    if incoming_message.lower().startswith('schedule:'):
        task, time = parse_schedule(incoming_message)
        if task and time:
            try:
                # Add a new job to the scheduler
                job_id = f"{from_number}_{task.replace(' ', '_')}"
                user_schedules[from_number] = {'task': task, 'time': time, 'job_id': job_id}
                
                # Schedule the job to run every day at the specified time
                scheduler.add_job(
                    func=send_reminder,
                    trigger='cron',
                    hour=int(time.split(':')[0]),
                    minute=int(time.split(':')[1]),
                    args=[from_number, task],
                    id=job_id,
                    replace_existing=True
                )
                
                print(f"Scheduled job for {from_number} at {time} for task: {task}")
                response.message(f"✅ Your daily reminder for '{task}' has been scheduled for {time}.")
            except Exception as e:
                response.message(f"❌ Could not schedule your reminder. Please ensure the time format is correct (e.g., '14:30'). Error: {e}")
        else:
            response.message("❌ Invalid schedule format. Please use 'schedule: <your task> at <HH:MM>'.")
    
    elif incoming_message.lower() == 'list':
        if from_number in user_schedules:
            schedule = user_schedules[from_number]
            response.message(f"📅 Your current daily reminder is set for {schedule['time']}: '{schedule['task']}'.")
        else:
            response.message("❌ You do not have any reminders scheduled yet. Send 'schedule: <your task> at <HH:MM>' to get started.")

    elif incoming_message.lower() == 'clear':
        if from_number in user_schedules:
            job_id = user_schedules[from_number]['job_id']
            if scheduler.get_job(job_id):
                scheduler.remove_job(job_id)
                del user_schedules[from_number]
                response.message("🗑️ Your reminder has been cleared.")
            else:
                response.message("❌ No active reminder found to clear.")
        else:
            response.message("❌ You do not have any reminders scheduled.")
            
    else:
        response.message("Hello! I'm a WhatsApp Daily Scheduler Bot. You can send me the following commands:\n\n"
                         "• `schedule: <your task> at <HH:MM>` to set a new reminder.\n"
                         "• `list` to see your current reminder.\n"
                         "• `clear` to delete your reminder.")

    return str(response)

# --- Application Entry Point ---

if __name__ == '__main__':
    # Start the scheduler
    scheduler.start()
    
    # Shut down the scheduler when the app exits
    atexit.register(lambda: scheduler.shutdown(wait=False))
    
    # Run the Flask application
    app.run(port=5000, debug=True)
