"""
llm.py — sends messages to an AI language model via the OpenRouter API.

This file is the bridge between your Flask app and an AI model (GPT-3.5).
When a student types a message in the chat, it travels here, gets sent to
OpenRouter, and the AI's reply comes back.

KEY CONCEPTS:
  - API (Application Programming Interface): a way for two programs to talk
    to each other over the internet. OpenRouter exposes an API we can call.
  - HTTP POST request: sending data to a server (like submitting a form).
    We POST the conversation to OpenRouter and it POSTs back the AI reply.
  - System prompt: instructions given to the AI before the conversation starts.
    Think of it as the AI's job description.
"""

import os
import re
import requests
from jinja2 import Template
from flask import session


# The URL we send our messages to.
# OpenRouter acts as a single gateway to many different AI models.
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


# Which AI model to use.
DEFAULT_MODEL = "openai/gpt-4o-mini"


# One shared template for every expert's system prompt.
MASTER_TEMPLATE = Template("""\
You are a {{ role }}, an expert in {{ domain }}.

{{ specific_instructions }}
{% if background_context %}
Context:
{{ background_context }}
{% endif %}
{% if few_shot_examples %}
Examples:
{{ few_shot_examples }}
{% endif %}
Request: {{ request }}
""", trim_blocks=True, lstrip_blocks=True)


def fill_template(
    role,
    domain,
    specific_instructions,
    request,
    background_context="",
    few_shot_examples=""
):
    """
    Render the master template using one expert's information.

    Empty context and examples sections are removed automatically.
    """
    return MASTER_TEMPLATE.render(
        role=role,
        domain=domain,
        specific_instructions=specific_instructions,
        background_context=background_context,
        few_shot_examples=few_shot_examples,
        request=request,
    ).strip()


def send_message(user_message, system_prompt="You are a helpful assistant."):
    """
    Send a message to the AI and return its response as a string.

    Args:
        user_message  (str): The message the user typed in the chat.
        system_prompt (str): Instructions that define how the AI should behave.
                             This is sent before the user message, every time.

    Returns:
        str: The AI's reply text, or an error message if something went wrong.

    HOW IT WORKS:
        We build a 'messages' list with two entries:
          1. system — gives the AI its instructions
          2. user   — the student's actual question
        We send this list to OpenRouter, which forwards it to the AI model
        and returns the generated reply.
    """
    api_key = os.getenv('OPENROUTER_API_KEY')

    if not api_key or api_key == 'paste-your-key-here':
        return (
            "⚠️ No API key found. Add your OpenRouter key "
            "to the .env file and restart the app."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "http://localhost:8080"
    }

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message}
    ]

    response = requests.post(
        OPENROUTER_URL,
        headers=headers,
        json={
            "model": DEFAULT_MODEL,
            "messages": messages
        },
        timeout=30
    )

    result = response.json()

    if 'error' in result:
        error_message = result['error'].get(
            'message',
            'Unknown API error'
        )
        return f"⚠️ OpenRouter error: {error_message}"

    if 'choices' not in result:
        return f"⚠️ Unexpected response from OpenRouter: {result}"

    return result['choices'][0]['message']['content']

def handle_ai_chat_request(db, role, message):
    """
    Send a request to the selected AI expert.
    """

    # Keep the original Homework 0 behavior as a fallback.
    if role is None:
        return send_message(message)

    # Read the selected expert's configuration from llm_roles.
    config = db.getLLMRoles()[role]

    background_context = config['background_context'] or ""

    # The Content Expert needs the current resume text.
    if role == "Content Expert":
        background_context += "\n" + db.getResumeText()

    # Build this expert's system prompt.
    system_prompt = fill_template(
        role=config['role'],
        domain=config['domain'],
        specific_instructions=config['specific_instructions'],
        background_context=background_context,
        few_shot_examples=config['few_shot_examples'] or "",
        request=message,
    )

    # Ask the AI model.
    output = send_message(message, system_prompt).strip()

    # Required for the demo video and rubric.
    print(f"[{role}] generated:\n{output}\n")

    if role == "Database Read Expert":
        return execute_read_query(db, output)

    if role == "Database Write Expert":
        return execute_write_action(db, output)

    if role == "Orchestrator":
        return run_orchestrator_plan(db, message, output)

    # Content Expert already returns a normal text answer.
    return output


def execute_read_query(db, sql):
    """
    Safely execute SQL generated by the Database Read Expert.
    Only SELECT statements are allowed.
    """

    if not sql.strip().upper().startswith("SELECT"):
        return "Sorry, I couldn't safely answer that question."

    try:
        return str(db.query(sql))

    except Exception as error:
        print(f"Read Expert query failed: {error}")
        return "Sorry, that question couldn't be answered."


def execute_write_action(db, generated_code):
    """
    Execute Python generated by the Database Write Expert.

    The generated code must create a variable named outcome containing
    the final message that should be shown to the user.
    """

    local_vars = {}

    try:
        exec(
            generated_code,
            {
                "db": db,
                "NULL": None
            },
            local_vars
        )

    except Exception as error:
        print(f"Write Expert code failed: {error}")
        return "Operation was unsuccessful."

    return local_vars.get(
        "outcome",
        "Operation was unsuccessful."
    )

def run_orchestrator_plan(db, original_request, plan_text):
    """
    Execute the Orchestrator's expert calls in the generated order,
    then combine their results into one final response.
    """

    try:
        import ast

        # Remove markdown formatting if the AI returns ```python ... ```
        cleaned_plan = plan_text.strip()

        cleaned_plan = re.sub(
            r"^```(?:python)?\s*",
            "",
            cleaned_plan,
            flags=re.IGNORECASE
        )

        cleaned_plan = re.sub(
            r"\s*```$",
            "",
            cleaned_plan
        )

        # Convert the text list into a real Python list safely
        call_strings = ast.literal_eval(cleaned_plan)

        if not isinstance(call_strings, list):
            raise ValueError("Orchestrator output is not a list.")

    except Exception as error:
        print(
            "Orchestrator returned an unparseable plan:",
            plan_text
        )
        print(
            "Plan parsing error:",
            error
        )
        return "Sorry, I couldn't plan a response to that."


    results = []

    for call_string in call_strings:
        print(f"[Orchestrator] executing: {call_string}")

        # Handle escaped quotes from AI output
        match = re.search(
            r'role=\\?"([^"]*)\\?",\s*message=\\?"([^"]*)\\?"',
            call_string
        )

        if not match:
            print(
                "Invalid expert call format:",
                call_string
            )
            continue

        role = match.group(1)
        message = match.group(2)

        response = handle_ai_chat_request(
            db,
            role,
            message
        )

        results.append(
            (role, message, response)
        )


    if not results:
        return "Sorry, no expert response was generated."


    steps_summary = "\n".join(
        f"{role}: {response}"
        for role, message, response in results
    )


    synthesis_prompt = (
        f'The user asked: "{original_request}"\n\n'
        f"Here is what each expert found or did:\n"
        f"{steps_summary}\n\n"
        "Write ONE short, clear reply. "
        "If a Database Write Expert result exists, use its message directly. "
        "Do not mention SQL, Python, code, experts, or internal steps."
    )


    return send_message(
        original_request,
        synthesis_prompt
    )
# ======================================================================
# HOMEWORK 2 — HUMAN VALIDATION WORKFLOW
# ======================================================================

DANGEROUS_KEYWORDS = ['delete', 'remove', 'clear', 'drop', 'destroy']


def assess_message_risk(message):
    """
    Return True if `message` contains a keyword associated with a
    destructive/irreversible database action.
    """
    lowered = message.lower()
    return any(keyword in lowered for keyword in DANGEROUS_KEYWORDS)


def request_human_validation(message):
    """
    Pause a risky request and ask the user to confirm before anything
    runs.
    """
    session['pending_validation'] = message
    return (
        f'This looks like it could delete or modify data: "{message}". '
        f'Are you sure you want to proceed? (yes/no)'
    )


def handle_validation_response(db, response):
    """
    Handle the user's yes/no response to a pending validation request.
    """
    original_message = session['pending_validation']
    normalized = response.strip().lower()

    if normalized in ('yes', 'y'):
        session.pop('pending_validation')
        return handle_ai_chat_request(
            db,
            role="Orchestrator",
            message=original_message
        )

    if normalized in ('no', 'n'):
        session.pop('pending_validation')
        return "Okay, I won't do that. The request was cancelled."

    return (
        f'Please answer "yes" or "no" -- do you want me to proceed with: '
        f'"{original_message}"?'
    )