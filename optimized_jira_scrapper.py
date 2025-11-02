import os
import time
import json
import requests
import concurrent.futures
from tqdm import tqdm
from pathlib import Path
from datetime import datetime

# ================================================
# CONFIGURATION
# ================================================

BASE_URL = "https://issues.apache.org/jira/rest/api/2/search"
OUTPUT_DIR = Path("output")
CHECKPOINT_DIR = Path("checkpoints")
MAX_RESULTS = 50  # Safe value for max results for each request
MAX_RETRIES = 5
RETRY_BACKOFF = 5
MAX_WORKERS = 5  # Safe number of concurrent requests

# Creates the 'output' folder and the 'checkpoints' folder
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)

# NOTE: Environment variables are typically read at runtime in a local setup.
JIRA_USERNAME = os.getenv("JIRA_USERNAME")
JIRA_API_TOKEN = os.getenv("JIRA_API_TOKEN")
# Required for private jira
AUTH = (JIRA_USERNAME, JIRA_API_TOKEN) if JIRA_USERNAME and JIRA_API_TOKEN else None


# ================================================
# SAFE REQUEST FUNCTION (with retries and backoff)
# ================================================

def safe_request(url, params=None):
    """
    Makes resilient HTTP GET requests with:
    - Retries for 429 and 5xx
    - Exponential backoff
    - Timeout and error handling
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            resp = requests.get(url, params=params, auth=AUTH, timeout=30)
            if resp.status_code == 200:
                return resp.json()
            elif resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", 60))
                print(f"⚠️  [429] Rate limit hit. Sleeping {retry_after}s...")
                time.sleep(retry_after)
            elif 500 <= resp.status_code < 600:
                wait = min(RETRY_BACKOFF * attempt, 60)
                print(f"⚠️  [{resp.status_code}] Server error. Retrying in {wait}s (attempt {attempt}/{MAX_RETRIES})...")
                time.sleep(wait)
            else:
                print(f"❌ [{resp.status_code}] Unexpected response from server: {url}")
                return None
        except requests.exceptions.RequestException as e:
            wait = min(RETRY_BACKOFF * attempt, 60)
            print(f"⚠️  Network error: {e}. Retrying in {wait}s (attempt {attempt}/{MAX_RETRIES})...")
            time.sleep(wait)
    print(f"❌ Failed after {MAX_RETRIES} retries for URL={url}")
    return None


# ================================================
# CHECKPOINTS
# ================================================

def load_checkpoint(project_key):
    """Loads the last startAt position for a project from a checkpoint file."""
    f = CHECKPOINT_DIR / f"{project_key}_checkpoint.json"
    if f.exists():
        try:
            with open(f, "r") as fp:
                data = json.load(fp)
                return data.get("last_startAt", 0), data.get("completed_pages", [])
        except json.JSONDecodeError:
            print(f"⚠️  Warning: Checkpoint file for {project_key} is corrupted. Starting from 0.")
            return 0, []
    return 0, []


def save_checkpoint(project_key, start_at, completed_pages):
    """Saves the current startAt position and completed pages for a project."""
    f = CHECKPOINT_DIR / f"{project_key}_checkpoint.json"
    with open(f, "w") as fp:
        json.dump({
            "last_startAt": start_at,
            "completed_pages": completed_pages,
            "last_updated": datetime.now().isoformat()
        }, fp, indent=2)


def clear_checkpoint(project_key):
    """Clears the checkpoint for a project to start fresh."""
    f = CHECKPOINT_DIR / f"{project_key}_checkpoint.json"
    if f.exists():
        f.unlink()
        print(f"🗑️  Cleared checkpoint for {project_key}")


# ================================================
# FETCH PAGINATED DATA
# ================================================

def get_total_issues(project_key):
    """
    Fetches the total number of issues for a given project.
    Returns None if the project doesn't exist or is inaccessible.
    """
    params = {"jql": f"project={project_key}", "maxResults": 1}
    data = safe_request(BASE_URL, params)
    if data is None:
        return None
    return data.get("total", 0)


def fetch_page(project_key, start_at):
    """
    Fetches a single page of issues for a project.
    Returns (start_at, issues_list, success_flag)
    
    CRITICAL: Always returns a tuple, never None
    """
    params = {
        "jql": f"project={project_key}",
        "startAt": start_at,
        "maxResults": MAX_RESULTS,
        "expand": "comment"
    }
    
    try:
        data = safe_request(BASE_URL, params)
        
        if data is None:
            # Request failed completely
            return start_at, [], False
        
        issues = data.get("issues", [])
        
        # Validate that issues is actually a list
        if not isinstance(issues, list):
            print(f"⚠️  Unexpected data type for issues at page {start_at}")
            return start_at, [], False
        
        return start_at, issues, True
        
    except Exception as e:
        print(f"❌ Exception in fetch_page for {start_at}: {e}")
        return start_at, [], False


# ================================================
# TRANSFORMATION LOGIC
# ================================================

def transform_issue(issue):
    """
    Convert a single JIRA issue into a structured JSONL record.
    Includes metadata, text, and derived tasks for LLM training/prompting.
    
    CRITICAL: Handles None/missing fields gracefully
    """
    if not issue or not isinstance(issue, dict):
        print(f"⚠️  Invalid issue data: {type(issue)}")
        return None
    
    try:
        fields = issue.get("fields", {})
        if not isinstance(fields, dict):
            print(f"⚠️  Invalid fields data for issue")
            return None
        
        key = issue.get("key", "")
        project = fields.get("project", {}).get("key", "") if isinstance(fields.get("project"), dict) else ""
        summary = fields.get("summary", "")
        description = fields.get("description") or ""
        
        status_obj = fields.get("status", {})
        status = status_obj.get("name", "") if isinstance(status_obj, dict) else ""
        
        reporter_obj = fields.get("reporter", {})
        reporter = reporter_obj.get("displayName", "Unknown") if isinstance(reporter_obj, dict) else "Unknown"
        
        assignee_obj = fields.get("assignee", {})
        assignee = assignee_obj.get("displayName", "Unassigned") if isinstance(assignee_obj, dict) else "Unassigned"
        
        priority_obj = fields.get("priority", {})
        priority = priority_obj.get("name", "None") if isinstance(priority_obj, dict) else "None"
        
        labels = fields.get("labels", [])
        if not isinstance(labels, list):
            labels = []
        
        created = fields.get("created", "")
        updated = fields.get("updated", "")
        
        issue_type_obj = fields.get("issuetype", {})
        issue_type = issue_type_obj.get("name", "") if isinstance(issue_type_obj, dict) else ""

        # Extract comments safely
        comment_obj = fields.get("comment", {})
        comments_data = comment_obj.get("comments", []) if isinstance(comment_obj, dict) else []
        comments = []
        
        if isinstance(comments_data, list):
            for c in comments_data:
                if isinstance(c, dict) and c.get("body"):
                    comments.append(c.get("body", "").strip())

        # Combine text for downstream NLP tasks
        full_text = f"{summary}\n\nDescription:\n{description}\n\nComments:\n" + "\n".join(comments)

        # Derived LLM tasks
        derived_tasks = {
            "summarization": f"Summarize this issue: {full_text[:500]}...",
            "classification": f"Classify the issue '{summary}' into categories like 'Bug', 'Improvement', 'Task', or 'Feature'.",
            "qna": f"Q: What is the main problem described in issue {key}?\nA: {description[:400]}..."
        }

        return {
            "issue_key": key,
            "project": project,
            "title": summary,
            "issue_type": issue_type,
            "status": status,
            "reporter": reporter,
            "assignee": assignee,
            "priority": priority,
            "labels": labels,
            "created": created,
            "updated": updated,
            "description": description.strip(),
            "comments": comments,
            "text": full_text.strip(),
            "derived_tasks": derived_tasks
        }
        
    except Exception as e:
        print(f"❌ Error transforming issue {issue.get('key', 'unknown')}: {e}")
        return None


# ================================================
# LOAD EXISTING DATA
# ================================================

def load_existing_data(project_key):
    """
    Loads existing scraped data to avoid duplication.
    Returns a dictionary mapping issue_key to the full record.
    """
    jsonl_file = OUTPUT_DIR / f"{project_key.lower()}_issues.jsonl"
    existing_data = {}
    
    if jsonl_file.exists():
        try:
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        record = json.loads(line)
                        existing_data[record.get("issue_key")] = record
            print(f"📂 Loaded {len(existing_data)} existing records for {project_key}")
        except Exception as e:
            print(f"⚠️  Warning: Could not load existing data for {project_key}: {e}")
    
    return existing_data


# ================================================
# SCRAPE ONE PROJECT (CONCURRENT WITH FIXED CHECKPOINTING)
# ================================================

def scrape_project(project_key, resume=True):
    """
    Scrapes all issues for a single project concurrently using thread pooling.
    Saves output in both JSON and JSONL formats.
    """
    print(f"\n{'='*60}")
    print(f"🚀 Scraper initiated for project: {project_key}")
    print(f"{'='*60}")
    
    if not resume:
        clear_checkpoint(project_key)

    total = get_total_issues(project_key)
    
    if total is None:
        print(f"❌ Project {project_key} not found or inaccessible. Skipping.")
        return []

    print(f"📊 Total issues found for {project_key}: {total}")

    if total == 0:
        print(f"⚠️  No issues to scrape for {project_key}")
        return []

    # Load checkpoint and existing data
    start_checkpoint, completed_pages_list = load_checkpoint(project_key)
    completed_pages = set(completed_pages_list)
    
    # Load existing data to avoid duplication
    existing_data = load_existing_data(project_key) if resume else {}

    # Calculate pages to fetch
    all_pages = list(range(0, total, MAX_RESULTS))
    pages_to_fetch = [p for p in all_pages if p not in completed_pages]
    
    if not pages_to_fetch:
        print(f"✅ All pages already completed for {project_key}!")
        return list(existing_data.values())

    print(f"📄 Resuming from issue index {start_checkpoint}")
    print(f"📄 Pages already completed: {len(completed_pages)}")
    print(f"📄 Pages to fetch: {len(pages_to_fetch)}")

    results = {}
    results.update(existing_data)
    
    failed_pages = []
    start_time = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(fetch_page, project_key, start): start for start in pages_to_fetch}

        with tqdm(total=len(pages_to_fetch), desc=f"{project_key} progress", unit="page") as pbar:
            for future in concurrent.futures.as_completed(futures):
                start_at = futures[future]
                
                try:
                    # CRITICAL: Unpack the tuple properly
                    page_start, issues, success = future.result()
                    
                    if not success:
                        failed_pages.append(start_at)
                        print(f"⚠️  Page starting at {start_at} failed")
                        pbar.update(1)
                        continue
                    
                    if not issues:
                        print(f"⚠️  No issues returned for page starting at {start_at}")
                        completed_pages.add(start_at)
                        pbar.update(1)
                        continue
                    
                    # Process each issue safely
                    issues_processed = 0
                    for issue in issues:
                        if issue is None:
                            continue
                        
                        transformed = transform_issue(issue)
                        if transformed and transformed.get("issue_key"):
                            results[transformed["issue_key"]] = transformed
                            issues_processed += 1
                    
                    if issues_processed > 0:
                        # Mark page as completed
                        completed_pages.add(start_at)
                        
                        # Calculate consecutive checkpoint
                        sorted_pages = sorted(completed_pages)
                        consecutive_max = 0
                        for page in sorted_pages:
                            if page == consecutive_max:
                                consecutive_max += MAX_RESULTS
                            else:
                                break
                        
                        save_checkpoint(project_key, consecutive_max, list(completed_pages))
                    else:
                        failed_pages.append(start_at)
                        
                except Exception as e:
                    failed_pages.append(start_at)
                    print(f"❌ Error processing page {start_at}: {e}")
                
                pbar.update(1)

    elapsed_time = time.time() - start_time
    
    # Convert results dict to list
    results_list = list(results.values())

    # Save structured JSON array
    json_file = OUTPUT_DIR / f"{project_key.lower()}_issues.json"
    with open(json_file, "w", encoding="utf-8") as f:
        json.dump(results_list, f, indent=2, ensure_ascii=False)

    # Save structured JSON Lines
    jsonl_file = OUTPUT_DIR / f"{project_key.lower()}_issues.jsonl"
    with open(jsonl_file, "w", encoding="utf-8") as f:
        for r in results_list:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    # Print summary
    print(f"\n{'='*60}")
    print(f"✅ Finished {project_key}")
    print(f"📊 Statistics:")
    print(f"   - Total issues scraped: {len(results_list)}")
    print(f"   - New issues: {len(results_list) - len(existing_data)}")
    print(f"   - Pages completed: {len(completed_pages)}/{len(all_pages)}")
    print(f"   - Failed pages: {len(failed_pages)}")
    print(f"   - Time elapsed: {elapsed_time:.2f}s")
    print(f"   - JSON output: {json_file}")
    print(f"   - JSONL output: {jsonl_file}")
    
    if failed_pages:
        print(f"⚠️  Failed pages (can be retried): {sorted(failed_pages)}")
    
    print(f"{'='*60}\n")

    return results_list


# ================================================
# MAIN ENTRYPOINT
# ================================================

def main():
    """
    Main execution function.
    Scrapes multiple Apache Jira projects.
    """
    projects = ["ACCUMULO", "ACE", "AMQCPP"]
    
    print("="*60)
    print("🔥 Apache Jira Scraper - Starting")
    print("="*60)
    print(f"Projects to scrape: {', '.join(projects)}")
    print(f"Output directory: {OUTPUT_DIR.absolute()}")
    print(f"Checkpoint directory: {CHECKPOINT_DIR.absolute()}")
    print(f"Max concurrent workers: {MAX_WORKERS}")
    print(f"Max results per page: {MAX_RESULTS}")
    print("="*60)
    
    all_results = {}
    overall_start = time.time()
    
    for project in projects:
        try:
            results = scrape_project(project, resume=True)
            all_results[project] = results
        except Exception as e:
            print(f"❌ Fatal error scraping {project}: {e}")
            continue
    
    overall_elapsed = time.time() - overall_start
    
    # Final summary
    print("\n" + "="*60)
    print("🎉 ALL PROJECTS COMPLETED")
    print("="*60)
    print(f"Total time: {overall_elapsed:.2f}s")
    print("\nSummary by project:")
    for project, results in all_results.items():
        print(f"  - {project}: {len(results)} issues")
    print("="*60)


if __name__ == "__main__":
    main()