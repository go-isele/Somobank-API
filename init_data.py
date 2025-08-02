import os
import re
import logging
import shutil
from pathlib import Path
from dotenv import load_dotenv
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader, Settings
from llama_index.vector_stores.chroma import ChromaVectorStore
from llama_index.core.storage.storage_context import StorageContext
from llama_index.llms.mistralai import MistralAI
from llama_index.embeddings.mistralai import MistralAIEmbedding
from llama_index.readers.legacy_office import LegacyOfficeReader
import chromadb

from app.constants import SUBJECT_DIRS

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()
mistral_api_key = os.getenv("MISTRAL_API_KEY")
if not mistral_api_key:
    raise ValueError("MISTRAL_API_KEY not found in .env file.")

# Configure LlamaIndex settings
Settings.llm = MistralAI(model="open-mixtral-8x7b", api_key=mistral_api_key)
Settings.embed_model = MistralAIEmbedding(model_name="mistral-embed", api_key=mistral_api_key)
Settings.chunk_size = 512


def extract_metadata(file_name, subject):
    try:
        metadata = {"subject": subject}
        file_name = os.path.basename(file_name)

        # Extract form
        form_pattern = r"Form (\d+)|F(\d+)"
        form_match = re.search(form_pattern, file_name, re.IGNORECASE)
        if form_match:
            metadata["form"] = form_match.group(1) or form_match.group(2)

        # Extract paper/exam type
        paper_pattern = r"PP(\d+)|P(\d+)"
        paper_match = re.search(paper_pattern, file_name, re.IGNORECASE)
        if paper_match:
            metadata["paper"] = paper_match.group(1) or paper_match.group(2)

        # Extract question/marking scheme
        if "ms" in file_name.lower():
            metadata["type"] = "marking scheme"
        elif "qns" in file_name.lower() or "qs" in file_name.lower():
            metadata["type"] = "questions"

        return metadata
    except Exception as e:
        logger.error(f"Error extracting metadata for {file_name}: {str(e)}")
        return {"subject": subject}  # Return subject metadata even if extraction fails


def check_persisted_index_files(storage_path):
    """
    Checks if the necessary LlamaIndex persistence files exist in the given path.
    This is a heuristic and might need to be adjusted based on LlamaIndex's internal structure.
    """
    required_files = ["docstore.json", "index_store.json"] # Add others if relevant, e.g., "vector_store.json" if using SimpleVectorStore
    for f_name in required_files:
        if not os.path.exists(os.path.join(storage_path, f_name)):
            return False
    return True

def initialize_indexes(subject=None, clear_existing=False):
    """Initialize or update VectorStoreIndex for each subject."""
    chroma_db_path = "/home/musolo/somoai/somoai_db"
    os.makedirs(chroma_db_path, exist_ok=True)
    chroma_client = chromadb.PersistentClient(path=chroma_db_path)

    subjects_to_process = SUBJECT_DIRS if subject is None else {subject: SUBJECT_DIRS.get(subject)}

    for subject, dir_path in subjects_to_process.items():
        if subject not in SUBJECT_DIRS:
            logger.warning(f"Invalid subject: {subject}. Skipping.")
            continue

        logger.info(f"Processing subject: {subject}")

        storage_path = f"storage/{subject}"
        collection_name = f"{subject}_exams"

        # 1️⃣ Clear existing index if requested
        if clear_existing:
            logger.info(f"Clearing existing index for {subject}.")
            try:
                collections = [c.name for c in chroma_client.list_collections()]
                if collection_name in collections:
                    chroma_client.delete_collection(name=collection_name)
                    logger.info(f"Deleted Chroma collection: {collection_name}")

                if os.path.exists(storage_path):
                    shutil.rmtree(storage_path, ignore_errors=True)
                    logger.info(f"Deleted storage directory: {storage_path}")

            except Exception as e:
                logger.error(f"Error clearing index for {subject}: {str(e)}.")
                continue

        # 2️⃣ Create / Get Chroma collection
        try:
            chroma_collection = chroma_client.get_or_create_collection(
                name=collection_name
            )
            vector_store = ChromaVectorStore(chroma_collection=chroma_collection)
            os.makedirs(storage_path, exist_ok=True)

            storage_context = StorageContext.from_defaults(vector_store=vector_store)

            # 3️⃣ Try loading an existing index
            docstore_path = os.path.join(storage_path, "docstore.json")
            if os.path.exists(docstore_path) and not clear_existing:
                try:
                    logger.info(f"Loading existing index for {subject}.")
                    index = VectorStoreIndex.from_vector_store(vector_store, storage_context=storage_context)
                    logger.info(f"Successfully loaded index for {subject}.")
                except Exception as e:
                    logger.warning(f"Error loading index for {subject}: {str(e)}. Will build new one.")
                    shutil.rmtree(storage_path, ignore_errors=True)
                    index = None
            else:
                index = None

            # 4️⃣ Build new index if needed
            if index is None:
                logger.info(f"Building new index for {subject} from documents.")
                reader = SimpleDirectoryReader(
                    input_dir=dir_path,
                    required_exts=[".docx", ".pdf", ".doc"],
                    recursive=True,
                    file_extractor={".doc": LegacyOfficeReader()}
                )
                documents = reader.load_data()
                if not documents:
                    logger.warning(f"No documents found in {dir_path}. Skipping {subject}.")
                    continue
                # Update document metadata
                for document in documents:
                    try:
                        file_name = os.path.basename(document.metadata["file_path"])
                        metadata = extract_metadata(file_name, subject)
                        document.metadata.update(metadata)
                        logger.debug(f"Extracted metadata for {file_name}: {metadata}")
                    except Exception as e:
                        logger.error(f"Error updating metadata for {file_name}: {str(e)}")
                logger.info(f"Loaded {len(documents)} documents for {subject}. Indexing...")
                index = VectorStoreIndex.from_documents(documents, storage_context=storage_context)
                storage_context.persist(persist_dir=storage_path)
                logger.info(f"Index persisted to {storage_path}")

            # 5️⃣ Test the index
            try:
                sample_query = f"Information about {subject} in the Kenyan KCSE curriculum."
                query_engine = index.as_query_engine(similarity_top_k=5)
                response = query_engine.query(sample_query)
                logger.info(f"Sample query successful for {subject}. Response snippet: {str(response)[:200]}")
            except Exception as e:
                logger.error(f"Error querying index for {subject}: {str(e)}")

        except Exception as e:
            logger.error(f"Error processing subject [{subject}]: {str(e)}")
            continue


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Initialize indexes for subjects.")
    parser.add_argument("--subject", type=str, help="Subject to index")
    parser.add_argument("--clear_existing", action="store_true", help="Clear existing indexes and rebuild from scratch")
    args = parser.parse_args()
    
    if args.subject:
        if args.subject in SUBJECT_DIRS:
            SUBJECT_DIRS = {args.subject: SUBJECT_DIRS[args.subject]}
        else:
            print(f"Invalid subject: {args.subject}")
            exit(1)
    
    initialize_indexes(clear_existing=args.clear_existing)