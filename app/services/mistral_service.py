from mistralai import Mistral, UserMessage
import re
import json
import ast
import os
from app.models.exams import GenerateExamRequest, GeneratedExamResponse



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
    lesson_type: str = "Single", 
    duration: int = 45, 
    user_query: str = ""
) -> str:
    client = Mistral(api_key=api_key)
    model = "mistral-large-latest"

    prompt = (
        f"You are an expert teacher/instructor in Kenyan Curriculums. "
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

        "\nBe specific and practical, and ensure the plan is actionable by subject the teacher."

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
        max_tokens=4000,
        temperature=0.3
    )

    return clean_markdown(response.choices[0].message.content)


async def generate_exam_with_mistral(
    api_key: str,
    exam_type: str,
    subject: str,
    topics: list,
    num_questions: int
) -> GeneratedExamResponse:
    """
    Generates exam questions in the Kenyan CBC context with step-by-step solutions,
    and enforces a strict JSON schema using Mistral structured outputs.
    """

    client = Mistral(api_key=api_key)
    model = "mistral-large-latest"

    # You can still use a guiding system prompt
    system_prompt = (
        "You are an expert Kenyan teacher following the Competency-Based Curriculum (CBC).\n"
        "Generate an exam following the given schema."
    )

    # User prompt carries the request
    user_prompt = {
        "examType": exam_type,
        "subject": subject,
        "topics": topics,
        "numQuestions": num_questions
    }

    response = client.chat.parse(
        model=model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": str(user_prompt)},
        ],
        response_format=GeneratedExamResponse,
        max_tokens=4000,
        temperature=0.5
    )

    # Parsed as Pydantic object
    parsed_exam: GeneratedExamResponse = response.choices[0].message.parsed

    print("Parsed exam:", parsed_exam)
    return parsed_exam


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

