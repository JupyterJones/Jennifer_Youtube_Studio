import os
import sys
import time
import random
import json
import re
import argparse
from pathlib import Path
from icecream import ic
#import google.generativeai as genai
from typing import List, Dict, Any, Optional, Tuple








# -------------------- Configuration & Constants --------------------
#DEFAULT_MODEL_NAME = 'gemini-1.5-flash-latest'
#API_KEY_IMPORT_PATH = Path("/home/jack/hidden") # Adjust if needed
DEEPSEEK_API_URL = "http://localhost:11434/api/generate"

def genai(full_prompt):
    print("🧠 Sending prompt to DeepSeek API...")
    try:
         payload = {
            "model": "deepseek-r1:7b",
            "prompt": full_prompt,
            "stream": False,
            "temperature": 0.75,
            "repetition_penalty": 1.15,
            "presence_penalty": 0.2,
            "frequency_penalty": 0.3,
          }

         response = requests.post(DEEPSEEK_API_URL, json=payload, timeout=350)
         ic(f"response: {response}")
         response.raise_for_status()

         response_json = json.loads(result.stdout)
         ic(f"response_json: {response_json}")         
         # Assuming the API returns the generated text in a 'response' key
         return response_json.get("response", "").strip()

    except json.JSONDecodeError:
        print("❌ ERROR: Failed to decode JSON response from the API.")
        ic(result.stdout)
        return None
    except Exception as e:
        print(f"❌ ERROR sending request to DeepSeek API: {e}")
        return None

DEFAULT_MODEL_NAME=genai(full_prompt="")

def ask_ai(prompt):
    model = route_model(prompt)

    payload = {
        "model": "deepseek-r1:7b",
        "prompt": prompt,
        "stream": False
    }

    try:
        response = requests.post(API_URL, json=payload)
        response.raise_for_status()
        data = response.json()
        reply = data.get("response", "[No response]")

        print("\n🤖 AI Response:\n" + reply)

        save_interaction(prompt, reply, model)

    except Exception as e:
        ic(f"Request error: {e}")

# Updated prompt to request JSON output
PROMPT_TEMPLATE = """
You are a professional Python code analysis and refactoring assistant.
Your task is to analyze the provided Python code session.

Instructions:
1. Identify any Python coding errors, potential bugs, or areas for improvement in terms of style (PEP 8), efficiency, or best practices.
2. Correct the identified errors and refactor the code for clarity and correctness. Pay attention to the context of common Python applications like Flask, FastAPI, data processing scripts, or web scrapers, if discernible.
3. If the original code is already correct and well-styled, leave it unchanged.
4. You are encouraged to add `icecream` (`ic()`) debug comments for important variables or logic flows if you think they would be beneficial for debugging, but do not overdo it.
5. If conversational text is part of the input session, preserve and integrate it appropriately with the code. If there's no conversational text, focus solely on the code.

Output Format:
Respond with a single JSON object. The JSON object MUST have the following keys:
- "rewritten_code": A string containing the complete, corrected, and refactored Python code session. If no changes were made, this should be the original code.
- "summary_of_changes": A string briefly describing the errors found and the changes made. If no changes were made, state "No changes made." or similar.
- "errors_identified": A boolean, true if errors were found and potentially corrected, false otherwise.

Here is the Python code session to analyze:
---
{code_session}
---
"""

# -------------------- Utility Functions --------------------

def load_progress(progress_file: Path) -> Dict[str, int]:
    if progress_file.exists():
        try:
            with progress_file.open('r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            ic(f"Warning: Progress file {progress_file} is corrupted. Starting fresh.")
            return {"last_index": -1}
    return {"last_index": -1}

def save_progress(progress_file: Path, index: int) -> None:
    with progress_file.open('w') as f:
        json.dump({"last_index": index}, f)

def load_and_split_sessions(file_path: Path) -> List[str]:
    try:
        with file_path.open('r', encoding='utf-8') as f:
            content = f.read()
        # If the file is a typical .py file, it will likely be one "session"
        # unless it intentionally uses "\n\n" as a separator for distinct blocks.
        sessions = content.split("\n\n")
        return [s.strip() for s in sessions if s.strip()]
    except Exception as e:
        print(f"ERROR reading file {file_path}: {e}")
        return []

def normalize_text(text: str) -> str:
    return re.sub(r'\s+', '', text).strip().lower()

def is_unchanged(original: str, rewritten: str) -> bool:
    return normalize_text(original) == normalize_text(rewritten)

# -------------------- File Writing --------------------

def append_to_file(filepath: Path, header: str, content: str) -> None:
    with filepath.open('a', encoding='utf-8') as f:
        f.write(f"\n{header}\n")
        f.write(content.strip() + "\n")
        f.write("=" * 60 + "\n")

# -------------------- Gemini Interaction --------------------

def analyze_and_rewrite(model: genai, session_text: str, index: int) -> Dict[str, Any]:
    """Analyzes code with Gemini and expects a JSON response."""
    try:
        filled_prompt = PROMPT_TEMPLATE.format(code_session=session_text)
        response = model.generate_content(filled_prompt)
        
        full_response_text = ""
        if hasattr(response, 'parts'):
            full_response_text = "".join(p.text for p in response.parts if hasattr(p, 'text'))
        elif hasattr(response, 'text'):
            full_response_text = response.text
        
        if not full_response_text:
            return {"status": "error", "message": f"No valid text response received from API for Index {index}."}

        # Attempt to parse the JSON response
        # Sometimes the API might return markdown ```json ... ```, try to strip it.
        if full_response_text.strip().startswith("```json"):
            full_response_text = full_response_text.strip()[7:-3].strip() # Remove ```json\n and \n```
        elif full_response_text.strip().startswith("```"): # More generic markdown code block
             full_response_text = full_response_text.strip()[3:-3].strip()


        api_result = json.loads(full_response_text)
        
        ic(f"Index {index} analyzed. Errors identified by AI: {api_result.get('errors_identified', 'N/A')}")
        return {
            "status": "success",
            "rewritten_code": api_result.get("rewritten_code", session_text), # Default to original if key missing
            "summary": api_result.get("summary_of_changes", "No summary provided by AI."),
            "errors_identified": api_result.get("errors_identified", False)
        }
    except json.JSONDecodeError as je:
        error_msg = f"ERROR: Could not parse JSON response for Index {index}: {je}\nRaw response: {full_response_text[:500]}..."
        ic(error_msg)
        return {"status": "error", "message": error_msg, "raw_response": full_response_text}
    except Exception as e:
        error_msg = f"ERROR: Could not analyze Index {index}: {e}"
        ic(error_msg)
        return {"status": "error", "message": error_msg}

# -------------------- Main Logic --------------------

def main():
    parser = argparse.ArgumentParser(description="Analyze Python code using Gemini AI.")
    parser.add_argument("input_file", type=Path, help="Path to the Python file to analyze.")
    parser.add_argument("-o", "--output_dir", type=Path, default=Path("gemini_analysis_output"),
                        help="Directory to save analysis results (default: gemini_analysis_output).")
    parser.add_argument("--model_name", type=str, default=DEFAULT_MODEL_NAME,
                        help=f"Gemini model name (default: {DEFAULT_MODEL_NAME}).")
    parser.add_argument("--api_key", type=str, help="Gemini API Key (optional, overrides environment/imported key).")
    parser.add_argument("--skip_confirmation", action="store_true", help="Skip confirmation before processing.")


    args = parser.parse_args()

    print("\n--- Gemini AI Code Analyzer ---")
    ic.configureOutput(prefix='Analyzer | ')

    # Create output directory if it doesn't exist
    args.output_dir.mkdir(parents=True, exist_ok=True)
    ic(f"Input file: {args.input_file}")
    ic(f"Output directory: {args.output_dir}")

 
    model = genai

    sessions = load_and_split_sessions(args.input_file)
    if not sessions:
        print(f"No processable sessions found in {args.input_file}. Exiting.")
        return

    # Define output file paths based on input file name
    base_filename = args.input_file.stem
    summary_output_path = args.output_dir / f"{base_filename}_gemini_summary.txt"
    rewritten_output_path = args.output_dir / f"{base_filename}_rewritten_code.txt" # Or .py if confident
    progress_file_path = args.output_dir / f"{base_filename}_progress.json"

    # Clear previous output files for this input file if starting fresh (or add option)
    # For now, it appends. User can manually delete if needed.
    ic(f"Summary will be saved to: {summary_output_path}")
    ic(f"Rewritten code will be saved to: {rewritten_output_path}")
    ic(f"Progress will be saved to: {progress_file_path}")
    
    if not args.skip_confirmation:
        confirm = input(f"Found {len(sessions)} session(s) to analyze from {args.input_file.name}. Proceed? (y/N): ")
        if confirm.lower() != 'y':
            print("Analysis cancelled by user.")
            sys.exit(0)


    progress = load_progress(progress_file_path)
    last_index = progress.get("last_index", -1)

    total_sessions = len(sessions)
    for idx, session_text in enumerate(sessions):
        if idx <= last_index:
            ic(f"Skipping session {idx + 1}/{total_sessions}, already processed.")
            continue

        ic(f"Processing session {idx + 1}/{total_sessions} (Index {idx})...")
        analysis_result = analyze_and_rewrite(model, session_text, idx)

        summary_content = ""
        rewritten_content = session_text # Default to original if error

        if analysis_result["status"] == "success":
            rewritten_content = analysis_result["rewritten_code"]
            summary_content = analysis_result["summary"]
            
            unchanged = is_unchanged(session_text, rewritten_content)
            change_tag = " [NO CHANGES]" if unchanged else " [CHANGES MADE]"
            
            summary_header = f"===== SUMMARY FOR SESSION INDEX {idx}{change_tag} ====="
            summary_content = f"AI identified errors: {analysis_result.get('errors_identified', 'N/A')}\n{summary_content}"
            
            rewritten_header = f"----- REWRITTEN SESSION INDEX {idx}{change_tag} -----"
        else: # Error case
            summary_content = f"Analysis failed.\n{analysis_result['message']}"
            if "raw_response" in analysis_result:
                 summary_content += f"\nRaw AI Response (partial): {analysis_result['raw_response'][:500]}"
            rewritten_content = f"### ERROR PROCESSING SESSION {idx} ###\n{session_text}\n### END ERROR ###"
            summary_header = f"===== ERROR SUMMARY FOR SESSION INDEX {idx} ====="
            rewritten_header = f"----- ERROR IN SESSION INDEX {idx} -----"
            ic(f"Error processing session {idx}: {analysis_result['message']}")

        append_to_file(summary_output_path, summary_header, summary_content)
        append_to_file(rewritten_output_path, rewritten_header, rewritten_content)
        save_progress(progress_file_path, idx)

        if idx < total_sessions - 1: # No need to wait after the last session
            wait_time = random.randint(2, 5) # Keep the rate limiting
            ic(f"Waiting {wait_time} seconds before next session...")
            time.sleep(wait_time)

    print(f"\nAll {total_sessions} session(s) from {args.input_file.name} analyzed.")
    print(f"Results saved in {args.output_dir.resolve()}")

# -------------------- Entry Point --------------------

if __name__ == "__main__":
    main()