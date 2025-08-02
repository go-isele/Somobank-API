from mistralai import Mistral, UserMessage
import re
import json
import ast
import os

def clean_markdown(md: str) -> str:
    """
    Removes triple backtick-wrapped code fences from the markdown content.
    """
    return re.sub(r"^```(?:\w+)?\n(.*?)\n```$", r"\1", md.strip(), flags=re.DOTALL)

def generate_lesson_plan(
    api_key: str, 
    topic: str, 
    grade_level: str,
    subject: str, 
    duration: int = 45, 
    user_query: str = ""
) -> str:
    client = Mistral(api_key=api_key)
    model = "mistral-small-latest"

    prompt = (
        f"You are an expert teacher/instructor. "
        f"Create a comprehensive, high-quality lesson plan for a {duration}-minute class on '{topic}' "
        f"for {grade_level} students in {subject}.\n"
        f"Follow this structure:\n"
        "1. **Learning Objectives:** (3-5 clear bullet points)\n"
        "2. **Materials/Resources Needed:**\n"
        "3. **Lesson Introduction (Engage):**\n"
        "4. **Main Activities (Explore/Explain):**\n"
        "5. **Assessment (Evaluate):**\n"
        "6. **Differentiation/Adaptations:**\n"
        "7. **Closure/Reflection:**\n"
        "8. **Homework/Extension (if appropriate):**\n"
        "9. **Estimated Timing for Each Section:**\n"
        "10. **Opportunities for student collaboration, creativity, and critical thinking.**\n"
    )

    if user_query:
        prompt += f"\nAdditional instructions or context: {user_query}\n"

    prompt += (
        "\nReturn the lesson plan as plain text using Markdown syntax for formatting (e.g. # for headings, - for bullets). "
        "Do **not** use triple backticks (```) or any code fences. "
        "Just output raw markdown text directly, without wrapping it as a code block."

        "\nWhen including math formulas:"
        "- Use LaTeX formatting"
        "- Block equations: `\\[ ... \\]`"
        "- Inline equations: `\\( ... \\)`"
        "- Avoid bold (`**`) formatting inside math expressions"
        "- Escape any LaTeX-specific characters properly"

        "\nBe specific and practical, and ensure the plan is actionable by any teacher."

        f"\nExample Output:\n"
        f"# Lesson Plan: {topic} (Grade {grade_level} {subject})\n"
        "## Learning Objectives\n"
        "- Identify the main stages of the water cycle\n"
        "- Understand evaporation, condensation, and precipitation\n"
        "## Materials/Resources Needed\n"
        "- Diagrams\n"
        "- Water, kettle, and glass container\n"
    )

    messages = [UserMessage(content=prompt)]

    response = client.chat.complete(
        model=model,
        messages=messages,
        max_tokens=1800,
        temperature=0.4
    )

    return clean_markdown(response.choices[0].message.content)


async def generate_exam_with_mistral(
    api_key: str,
    exam_type: str, 
    subject: str, 
    topics: list, 
    num_questions: int
    ) -> str:
    """
    Generates exam questions in the Kenyan CBC context with step-by-step solutions.
    """
    prompt = (
        f"You are an expert Kenyan teacher following the Competency-Based Curriculum (CBC).\n"
        f"Generate a {exam_type} for the subject {subject} (topics: {', '.join(topics)}).\n"
        f"Level: {exam_type} exam.\n\n"
        "Create {num_questions} questions.\n"
        "Return in JSON format as a list of objects, each object having:\n\n"
        "- \"question\": the question text\n"
        "- \"answer\": the correct final answer\n"
        "- \"solution\": a step-by-step explanation of how to solve the question\n\n"
        "Do not include multiple-choice options.\n"
        "Only return valid JSON, no code blocks or extra commentary.\n"
        "Example:\n\n"
        "[\n"
        "    {\n"
        "        \"question\": \"Solve for x: 2x + 3 = 11\",\n"
        "        \"answer\": \"x = 4\",\n"
        "        \"solution\": \"Subtract 3 from both sides: 2x = 8. Divide by 2: x = 4\"\n"
        "    }\n"
        "]"
    )

    client = Mistral(api_key=api_key)
    model = "mistral-small-latest"

    response = client.chat.complete(
        model=model,
        messages=[UserMessage(content=prompt)],
        max_tokens=1500,
        temperature=0.5
    )

    print(f"LLM Response: {response.choices[0].message.content}")

    raw_output = response.choices[0].message.content
    return extract_json_from_llm(raw_output)



def extract_json_from_llm(output: str):
    """
    Extracts valid JSON (as Python object) from LLM output.
    Handles:
    - JSON with double quotes
    - Python-like list with single quotes
    - Wrapped with code fences or text
    """
    if isinstance(output, list) or isinstance(output, dict):
        # LLM already returned a Python object
        return output

    # Remove code fences
    cleaned = re.sub(r"```(?:json)?", "", output)
    cleaned = cleaned.replace("```", "").strip()

    # Extract JSON-like array/object
    match = re.search(r"(\[.*\]|\{.*\})", cleaned, re.DOTALL)
    if not match:
        raise ValueError("No JSON structure found in LLM output")

    json_str = match.group(1).strip().replace('%', '%%')


    # Try normal JSON parsing first
    try:
        return json.loads(json_str)
    except json.JSONDecodeError:
        # Fallback to Python literal eval for single quotes
        try:
            return ast.literal_eval(json_str)
        except Exception as e:
            raise ValueError(f"Could not parse JSON or Python literal: {e}")

