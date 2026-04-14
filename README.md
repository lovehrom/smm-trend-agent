# SMM Trend Agent

AI-powered trend discovery tool for social media marketers. Scrapes HackerNews, Reddit, Pinterest, Twitter/X, and YouTube Shorts to find viral content ideas and trending topics.

## Features

- **5 scraping sources** - HackerNews, Reddit, Pinterest, Twitter/X, YouTube Shorts
- **AI content analysis** - evaluates viral potential and SMM relevance (OpenRouter multi-model)
- **Feedback system** - track which ideas performed well
- **Metrics filtering** - filter trends by engagement, recency, and relevance
- **Source validation** - verify content authenticity
- **GUI interface** - desktop application for browsing trends
- **Database** - persistent SQLite storage for trends and analytics
- **Performance monitoring** - logging and error reporting

## Key Implementation Details

- **5 scraping engines** — dedicated parsers for HackerNews API, Reddit API, Pinterest, Twitter/X, and YouTube Shorts
- **Source validation** — content authenticity verification before adding trends to the database
- **AI content scoring** — LLM-based evaluation of viral potential and SMM relevance (OpenRouter multi-model)
- **Feedback loop** — tracks user ratings on recommendations to continuously improve scoring accuracy
- **Engagement metrics filtering** — filters trends by engagement rate, freshness, and reach
- **Desktop GUI** — Tkinter-based interface with tables, filters, and trend browsing
- **Multi-format output** — export discovered trends in JSON and CSV formats

## Tech Stack

**Language:** Python 3.11+  
**AI:** OpenRouter API (multi-model support)  
**GUI:** Tkinter  
**Database:** SQLite  
**Scraping:** Custom parsers (API + web)


## Key Implementation Details

### Multi-Platform Scraping Engines
- 5 dedicated scrapers: HackerNews (API), Reddit (API), Pinterest, Twitter/X, YouTube Shorts
- Each scraper handles authentication, rate limiting, and data normalization independently

### AI Content Analysis
- LLM-powered scoring of viral potential and SMM relevance
- Source validation — content authenticity verification before adding to results

### Analytics & Export
- Engagement metrics filtering (reach, recency, relevance score)
- User feedback loop — track which ideas performed well to improve recommendations
- Multi-format export (JSON, CSV)
- Desktop GUI with Tkinter — tables, filters, search

## Setup

`ash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your OpenRouter API key
python main.py
`

## Architecture

`
smm-trend-agent/
main.py              # Entry point
config.py            # Configuration
gui.py               # Desktop GUI
analyzer.py          # (legacy) AI analysis entry
source_validator.py  # Content authenticity verification
monitoring.py        # Performance logging
error_reporting.py   # Error reporting
task_monitor.py      # Task monitoring
utils.py             # Utilities
resource_utils.py    # Resource helpers
build.py             # Build script
sources/             # Data collection modules
    hackernews.py
    reddit.py
    pinterest.py
    twitter.py
    youtube_shorts.py
ai/                  # AI analysis
    analyzer.py
    model_selector.py
    models.txt
db/                  # Database & feedback
    database.py
    feedback.py
filters/             # Metrics filtering
    metrics_filter.py
prompts/             # AI prompts
    smm_analysis_v3.txt
`

## License

MIT