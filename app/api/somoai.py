from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import APIKeyHeader
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from typing import List
from tenacity import retry, wait_fixed, stop_after_attempt
import llama_index
from llama_index.core import VectorStoreIndex, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.core.storage.storage_context import StorageContext
from llama_index.core.agent import ReActAgent
from llama_index.llms.mistralai import MistralAI
from llama_index.embeddings.mistralai import MistralAIEmbedding
from llama_index.core.tools import FunctionTool
import os
import chromadb
from jinja2 import Environment, FileSystemLoader, select_autoescape
from app.constants import SUBJECT_DIRS
from app.dependencies.auth import get_api_key
from app.config import settings, Settings as AppSettings
import logging

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


router = APIRouter(
    tags=["SomoAI"],
)
# --- Models ---
class QuestionRequest(BaseModel):
    query: str
    subject: str

class QuestionItem(BaseModel):
    question: str
    answer_guideline: str

class ExamResponse(BaseModel):
    questions: List[QuestionItem]
    


# # --- LLM Configuration ---
# Settings.llm = MistralAI(model="open-mixtral-8x7b", api_key=settings.MISTRAL_API_KEY)
# Settings.embed_model = MistralAIEmbedding(model_name="mistral-embed", api_key=settings.MISTRAL_API_KEY)
# Settings.chunk_size = 512

def get_settings():
    return settings

# Configure Jinja
template_env = Environment(
    loader=FileSystemLoader("app/templates"),
    autoescape=select_autoescape()
)

def render_prompt(template_name: str, context: dict) -> str:
    template = template_env.get_template(template_name)
    return template.render(**context)

def configure_llama_index():
    s = get_settings()  # call it directly, do NOT use Depends()

    Settings.llm = MistralAI(
        model=s.model_name,
        api_key=s.mistral_api_key.get_secret_value()
    )
    Settings.embed_model = MistralAIEmbedding(
        model_name=s.embed_model_name,
        api_key=s.mistral_api_key.get_secret_value()
    )
    Settings.chunk_size = s.chunk_size

# --- Vector Store Setup ---
chroma_client = chromadb.PersistentClient(path="/home/musolo/somoai/somoai_db")
INDEXES = {}

def load_indexes():
    for subject, dir_path in SUBJECT_DIRS.items():
        storage_path = f"storage/{subject}"
        collection_name = f"{subject}_exams"
        if not os.path.exists(storage_path):
            continue
        try:
            chroma_collection = chroma_client.get_or_create_collection(name=collection_name)
            vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
            storage_context = StorageContext.from_defaults(vector_store=vector_store, persist_dir=storage_path)
            index = VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)
            INDEXES[subject] = index
        except Exception as e:
            print(f"Error loading {subject}: {e}")

configure_llama_index()
load_indexes()

# --- Agent Tools ---
def search_documents(query: str, subject: str) -> str:
    if subject not in INDEXES:
        raise ValueError(f"Invalid subject: {subject}")
    query_engine = INDEXES[subject].as_query_engine(similarity_top_k=3)
    return str(query_engine.query(query))

def generate_questions(prompt: str) -> str:
    return str(Settings.llm.complete(prompt))

search_tool = FunctionTool.from_defaults(
    fn=search_documents, name="search_documents", description="Search relevant exam papers."
)
generate_tool = FunctionTool.from_defaults(
    fn=generate_questions, name="generate_questions", description="Generate questions based on context."
)

def create_agent(subject: str) -> ReActAgent:
    return ReActAgent.from_tools(
        tools=[search_tool, generate_tool],
        llm=Settings.llm,
        verbose=True,
        system_prompt=f"""
            You are an expert at creating high quality exam questions aligned with Kenyan KCSE and CBC curriculums for the subject: {subject}.
            Use 'search_documents' tool first. If nothing found, fall back to general knowledge.
        """
    )

@retry(wait=wait_fixed(2), stop=stop_after_attempt(3))
async def run_agent(agent, query: str):
    return await agent.achat(query)

@router.post("/generate-questions")
async def generate_questions_endpoint(
    request: QuestionRequest,
    api_key: str = Depends(get_api_key)
):
    subject = request.subject.lower()
    if subject not in INDEXES:
        raise HTTPException(status_code=400, detail=f"Invalid subject: {request.subject}")

    agent = create_agent(subject)

    try:
        context = search_documents(request.query, subject)
    except Exception:
        context = "No relevant documents found."

    final_prompt = render_prompt("generate_questions_prompt.j2", {
        "subject": subject,
        "query": request.query,
        "context": context,
    })

    response = await run_agent(agent, final_prompt)

    logger.info("✅ Agent response length: %d", len(str(response)))

    # Make sure response is fully encoded
    payload = {
        "questions": str(response),
        "context_used": True,
        "subject": request.subject,
    }

    return JSONResponse(content=jsonable_encoder(payload))

@router.get("/subjects")
async def available_subjects(api_key: str = Depends(get_api_key)):
    return {"subjects": list(INDEXES.keys())}
