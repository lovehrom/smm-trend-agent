# SMM Trend Agent

AI-powered trend discovery tool for social media marketers. Scrapes HackerNews, Reddit, Pinterest, Twitter/X, and YouTube Shorts to find viral content ideas and trending topics.

## Features

- **5 scraping sources** — HackerNews, Reddit, Pinterest, Twitter/X, YouTube Shorts
- **AI content analysis** — evaluates viral potential and SMM relevance (OpenRouter multi-model)
- **Feedback system** — track which ideas performed well
- **Metrics filtering** — filter trends by engagement, recency, and relevance
- **Source validation** — verify content authenticity
- **GUI interface** — desktop application for browsing trends
- **Database** — persistent SQLite storage for trends and analytics
- **Performance monitoring** — logging and error reporting

## Tech Stack

**Language:** Python 3.11+  
**AI:** OpenRouter API (multi-model support)  
**GUI:** Tkinter  
**Database:** SQLite  
**Scraping:** Custom parsers (API + web)

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your OpenRouter API key
python main.py
```

## Architecture

```
smm-trend-agent/
├── main.py              # Entry point
├── config.py            # Configuration
├── gui.py               # Desktop GUI
├── analyzer.py          # (legacy) AI analysis entry
├── source_validator.py  # Content authenticity verification
├── monitoring.py        # Performance logging
├── error_reporting.py   # Error reporting
├── task_monitor.py      # Task monitoring
├── utils.py             # Utilities
├── resource_utils.py    # Resource helpers
├── build.py             # Build script
├── sources/             # Data collection modules
│   ├── hackernews.py
│   ├── reddit.py
│   ├── pinterest.py
│   ├── twitter.py
│   └── youtube_shorts.py
├── ai/                  # AI analysis
│   ├── analyzer.py
│   ├── model_selector.py
│   └── models.txt
├── db/                  # Database & feedback
│   ├── database.py
│   └── feedback.py
├── filters/             # Metrics filtering
│   └── metrics_filter.py
└── prompts/             # AI prompts
    └── smm_analysis_v3.txt
```

## License

MIT
