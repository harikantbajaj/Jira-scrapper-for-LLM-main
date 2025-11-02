# 🔥 Apache Jira Scraper for LLM Training

<div align="center">

![Python](https://img.shields.io/badge/python-3.8+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Status](https://img.shields.io/badge/status-production-brightgreen.svg)
[![Code Quality](https://img.shields.io/badge/code%20quality-A+-success.svg)](https://github.com/yourusername/jira-scraper)

**A high-performance, fault-tolerant web scraper that transforms Apache Jira issues into LLM-ready training data**

[Features](#-features) • [Quick Start](#-quick-start) • [Architecture](#-architecture) • [Performance](#-performance) • [Documentation](#-documentation)

</div>

---

## 📖 Overview

This scraper efficiently extracts public issue data from Apache's Jira instance and transforms it into structured JSONL datasets optimized for Large Language Model training. Built with production-grade reliability, it handles 6,000+ issues in under 40 seconds with zero failures.

### 🎯 Why This Scraper?

- **⚡ Lightning Fast**: Concurrent processing with intelligent rate limiting
- **🛡️ Battle-Tested**: Comprehensive error handling for all edge cases
- **🔄 Resume Capability**: Smart checkpointing system prevents data loss
- **🎓 LLM-Ready**: Automatically generates derived tasks (summarization, classification, QnA)
- **📊 Production Quality**: Detailed logging, progress tracking, and statistics

---

## ✨ Features

### Core Capabilities

| Feature | Description |
|---------|-------------|
| **REST API Integration** | Uses official Jira REST API v2 for reliable, structured data access |
| **Concurrent Processing** | ThreadPoolExecutor with configurable workers for optimal throughput |
| **Smart Checkpointing** | Tracks completed pages with consecutive validation to prevent data loss |
| **Automatic Resume** | Resumes from last successful checkpoint on interruption |
| **Deduplication** | Intelligently merges existing data to avoid redundant scraping |
| **Comprehensive Error Handling** | Handles 429 rate limits, 5xx errors, timeouts, and malformed data |
| **Dual Output Formats** | Generates both JSON (complete array) and JSONL (streaming) formats |

### Data Extraction

- ✅ Issue metadata (status, priority, type, labels)
- ✅ Complete descriptions and comments
- ✅ User information (reporter, assignee)
- ✅ Timestamps (created, updated)
- ✅ Project relationships
- ✅ Derived LLM training tasks

---

## 🚀 Quick Start

### Prerequisites

```bash
Python 3.8+
pip (Python package manager)
```

### Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/jira-scraper.git
cd jira-scraper

# Create virtual environment
python -m venv .venv

# Activate virtual environment
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### requirements.txt

```txt
requests>=2.31.0
tqdm>=4.66.0
```

### Basic Usage

```bash
# Run the scraper
python optimized_jira_scrapper.py
```

That's it! The scraper will:
1. Create `output/` and `checkpoints/` directories
2. Fetch data from 3 Apache projects (ACCUMULO, ACE, AMQCPP)
3. Generate JSONL files ready for LLM training

### Output

```
output/
├── accumulo_issues.json     # 4,745 issues
├── accumulo_issues.jsonl    # Same data in JSONL format
├── ace_issues.json          # 539 issues
├── ace_issues.jsonl
├── amqcpp_issues.json       # 662 issues
└── amqcpp_issues.jsonl
```

---

## 🏗️ Architecture

### Design Philosophy

This scraper follows three core principles:

1. **API-First Approach**: REST API over HTML scraping for stability and structure
2. **Fail-Safe Operations**: Never lose data, always recoverable
3. **Performance with Respect**: Fast execution while respecting rate limits

### System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Main Controller                          │
│  - Project orchestration                                    │
│  - Result aggregation                                       │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
┌─────────────────────────────────────────────────────────────┐
│              Project Scraper (Per Project)                  │
│  - Load checkpoints & existing data                         │
│  - Calculate pages to fetch                                 │
│  - Coordinate concurrent workers                            │
└──────────────────┬──────────────────────────────────────────┘
                   │
                   ▼
         ┌─────────┴─────────┐
         │                   │
         ▼                   ▼
┌─────────────────┐  ┌─────────────────┐
│  Worker Pool    │  │  Checkpoint     │
│  (Concurrent)   │  │  Manager        │
│                 │  │                 │
│ • fetch_page()  │  │ • Save state    │
│ • Retry logic   │  │ • Load state    │
│ • Rate limit    │  │ • Validate      │
└────────┬────────┘  └─────────────────┘
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│              Data Transformation Pipeline                   │
│  1. Validate issue structure                                │
│  2. Extract metadata safely                                 │
│  3. Process comments                                        │
│  4. Generate derived tasks                                  │
│  5. Output to JSON/JSONL                                    │
└─────────────────────────────────────────────────────────────┘
```

### Key Components

#### 1. **Safe Request Handler**
```python
def safe_request(url, params=None):
    """Resilient HTTP with retries, backoff, and rate limit handling"""
```
- Exponential backoff (5s → 10s → 20s → 40s → 60s)
- Respects `Retry-After` headers
- Handles 429, 5xx, and network errors

#### 2. **Smart Checkpointing**
```python
{
  "last_startAt": 4750,
  "completed_pages": [0, 50, 100, 150, ...],
  "last_updated": "2024-11-02T10:30:00"
}
```
- Tracks individual completed pages
- Only advances checkpoint to **consecutive** pages
- Prevents data loss in concurrent execution

#### 3. **Concurrent Page Fetcher**
```python
with ThreadPoolExecutor(max_workers=5) as executor:
    futures = {executor.submit(fetch_page, key, start): start 
               for start in pages_to_fetch}
```
- Configurable worker pool (default: 5)
- Non-blocking parallel requests
- Progress tracking with tqdm

#### 4. **Data Transformer**
```python
def transform_issue(issue):
    """Converts raw Jira JSON to LLM-ready format"""
```
- Robust null/None handling
- Type validation at every step
- Generates derived training tasks

---

## 🛡️ Edge Cases Handled

### Network & API Errors

| Scenario | Handling Strategy |
|----------|-------------------|
| **429 Rate Limit** | Sleep for `Retry-After` duration, then retry |
| **5xx Server Error** | Exponential backoff up to 60s |
| **Network Timeout** | 30s timeout, retry with backoff |
| **Connection Error** | Catch and retry with increasing delays |
| **Invalid Response** | Validate JSON structure, skip if malformed |

### Data Quality Issues

| Scenario | Handling Strategy |
|----------|-------------------|
| **Missing Fields** | Default values (e.g., "Unassigned", "Unknown") |
| **Null Descriptions** | Convert to empty string |
| **Invalid Types** | Type checking before `.get()` operations |
| **Empty Comments** | Filter out, only include non-empty |
| **Malformed JSON** | Try-except with error logging, skip record |

### Concurrency Challenges

| Scenario | Handling Strategy |
|----------|-------------------|
| **Race Conditions** | Consecutive page validation in checkpoint |
| **Partial Failures** | Track failed pages separately |
| **Out-of-Order Completion** | Sort pages before checkpoint update |
| **Thread Crashes** | Exception handling per thread |

### Resume & Recovery

| Scenario | Handling Strategy |
|----------|-------------------|
| **Mid-Scrape Interruption** | Load checkpoint and resume |
| **Corrupted Checkpoint** | Start from 0 with warning |
| **Partial Data Files** | Load existing, merge with new |
| **Duplicate Prevention** | Use issue_key as unique identifier |

---

## ⚡ Performance

### Benchmarks

```
Total Issues Scraped: 5,946
Total Time: 36.36 seconds
Throughput: ~164 issues/second
Success Rate: 100% (0 failures)
```

### Project-Specific Stats

| Project | Issues | Pages | Time | Rate |
|---------|--------|-------|------|------|
| ACCUMULO | 4,745 | 95 | 26.54s | 179 iss/s |
| ACE | 539 | 11 | 3.28s | 164 iss/s |
| AMQCPP | 662 | 14 | 4.07s | 163 iss/s |

### Optimization Decisions

#### Why 5 Concurrent Workers?
- **Balance**: Fast enough without overwhelming the API
- **Respectful**: Stays well below typical rate limits
- **Reliable**: Lower chance of 429 errors
- **Tested**: Optimal for Apache Jira's public instance

#### Why 50 Results Per Page?
- **API Default**: Jira's recommended page size
- **Efficiency**: Reduces number of requests
- **Reliability**: Less likely to timeout

#### Why REST API Over HTML?
- **Stability**: API contracts don't change unexpectedly
- **Structure**: JSON is easier to parse than HTML
- **Performance**: No need for HTML parsing libraries
- **Completeness**: API provides more metadata
- **Official**: Supported by Atlassian

---

## 📊 Data Schema

### JSONL Record Structure

```json
{
  "issue_key": "ACCUMULO-4745",
  "project": "ACCUMULO",
  "title": "Improve tablet assignment performance",
  "issue_type": "Improvement",
  "status": "Resolved",
  "reporter": "John Developer",
  "assignee": "Jane Engineer",
  "priority": "Major",
  "labels": ["performance", "tablet-server"],
  "created": "2023-01-15T10:30:00.000+0000",
  "updated": "2023-06-20T14:45:00.000+0000",
  "description": "Full description text...",
  "comments": [
    "Comment from user 1...",
    "Comment from user 2..."
  ],
  "text": "Combined: title + description + comments for NLP",
  "derived_tasks": {
    "summarization": "Summarize this issue: [text]...",
    "classification": "Classify the issue '[title]' into categories...",
    "qna": "Q: What is the main problem described in issue ACCUMULO-4745?\nA: [excerpt]..."
  }
}
```

### Field Descriptions

| Field | Type | Description |
|-------|------|-------------|
| `issue_key` | string | Unique identifier (e.g., "ACCUMULO-1234") |
| `project` | string | Project key |
| `title` | string | Issue summary/title |
| `issue_type` | string | Bug, Feature, Improvement, Task, etc. |
| `status` | string | Open, Resolved, Closed, etc. |
| `reporter` | string | User who created the issue |
| `assignee` | string | User assigned to the issue |
| `priority` | string | Blocker, Critical, Major, Minor, Trivial |
| `labels` | array | Tags associated with issue |
| `created` | string | ISO 8601 timestamp |
| `updated` | string | ISO 8601 timestamp |
| `description` | string | Full issue description |
| `comments` | array | All comment bodies |
| `text` | string | Combined text for NLP tasks |
| `derived_tasks` | object | LLM training prompts |

---

## 🎓 LLM Training Use Cases

The derived tasks make this data immediately usable for:

### 1. **Summarization**
```
Input: Full issue text
Task: Generate concise summary
Use: Training abstractive summarization models
```

### 2. **Classification**
```
Input: Issue title and description
Task: Classify into Bug/Feature/Improvement/Task
Use: Training multi-class classifiers
```

### 3. **Question Answering**
```
Input: Issue context
Task: Answer specific questions about the issue
Use: Training QnA models for technical documentation
```

### 4. **Additional Possibilities**
- **Entity Extraction**: Extract product names, versions, components
- **Sentiment Analysis**: Analyze tone in comments
- **Duplicate Detection**: Find similar issues
- **Priority Prediction**: Predict issue priority from description
- **Time Estimation**: Estimate resolution time

---

## 🔧 Configuration

### Customizing Projects

Edit the `main()` function:

```python
def main():
    projects = ["ACCUMULO", "ACE", "AMQCPP"]  # Add your projects here
    # ... rest of code
```

Browse available projects: https://issues.apache.org/jira/projects

### Adjusting Performance

```python
# Reduce for stricter rate limiting
MAX_WORKERS = 3  # Default: 5

# Adjust page size (max: 100)
MAX_RESULTS = 50  # Default: 50

# Modify retry behavior
MAX_RETRIES = 5        # Default: 5
RETRY_BACKOFF = 5      # Default: 5 seconds
```

### Starting Fresh

```python
# In scrape_project() function
scrape_project(project, resume=False)  # Clears checkpoints
```

---

## 📈 Monitoring & Debugging

### Progress Tracking

The scraper provides real-time feedback:

```
ACCUMULO progress: 100%|████████████| 95/95 [00:26<00:00, 3.58page/s]
```

### Statistics Output

```
📊 Statistics:
   - Total issues scraped: 4745
   - New issues: 4389
   - Pages completed: 95/95
   - Failed pages: 0
   - Time elapsed: 26.37s
```

### Checkpoint Files

Located in `checkpoints/`:
```json
{
  "last_startAt": 4750,
  "completed_pages": [0, 50, 100, ...],
  "last_updated": "2024-11-02T10:30:00.123456"
}
```

### Debugging Tips

1. **Check failed pages**: Listed in output if any fail
2. **Inspect checkpoint**: Verify resume state
3. **Validate output**: Use `jq` to inspect JSONL
   ```bash
   cat output/accumulo_issues.jsonl | jq '.[0]'
   ```
4. **Monitor network**: Check if API is accessible
   ```bash
   curl https://issues.apache.org/jira/rest/api/2/search?jql=project=ACCUMULO&maxResults=1
   ```

---

## 🚧 Future Improvements

### Potential Enhancements

- [ ] **Incremental Updates**: Only fetch issues modified since last run
- [ ] **Multi-Format Export**: Add CSV, Parquet, SQLite outputs
- [ ] **Advanced Filtering**: JQL query customization
- [ ] **Attachment Downloads**: Scrape linked files and patches
- [ ] **Relationship Mapping**: Extract issue links (blocks, relates to)
- [ ] **Change History**: Track all status/field changes
- [ ] **Distributed Scraping**: Scale across multiple machines
- [ ] **Real-Time Monitoring**: WebSocket for live updates
- [ ] **ML Preprocessing**: Auto-tokenization for specific models
- [ ] **Data Validation**: Schema enforcement with Pydantic

### Scalability Options

For enterprise-scale scraping:
- Use **Redis** for distributed checkpointing
- Implement **message queues** (RabbitMQ/Kafka) for job distribution
- Add **database backend** (PostgreSQL) for data storage
- Create **REST API** for scraping-as-a-service
- Build **dashboard** for monitoring and analytics

---

## 🤝 Contributing

Contributions are welcome! Here's how:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

### Development Setup

```bash
# Install development dependencies
pip install -r requirements-dev.txt

# Run tests
pytest tests/

# Check code quality
flake8 optimized_jira_scrapper.py
black optimized_jira_scrapper.py
```

---

## 📜 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## 🙏 Acknowledgments

- **Apache Software Foundation**: For providing public Jira data
- **Atlassian**: For the Jira REST API
- **Python Community**: For excellent libraries (requests, tqdm)

---

## 📞 Contact & Support

- **Issues**: [GitHub Issues](https://github.com/yourusername/jira-scraper/issues)
- **Discussions**: [GitHub Discussions](https://github.com/yourusername/jira-scraper/discussions)

---

<div align="center">

**Built with ❤️ for the ML community**

⭐ Star this repo if you find it helpful!

</div>