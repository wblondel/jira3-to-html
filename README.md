# Jira Static Archive Generator

This project parses a Jira XML export and generates a read-only, purely static HTML archive of all projects, issues, and attachments. It also includes a global search feature powered by [Pagefind](https://pagefind.app/).

## Prerequisites

- Python 3
- [Poetry](https://python-poetry.org/) for Python dependency management
- [Pagefind](https://pagefind.app/) for generating the search index

---

## 1. Generating the Archive

The archive generation step converts your Jira XML and attachments into static HTML pages.

### Setup

1. **Install dependencies using Poetry:**
   ```bash
   poetry install
   ```

2. **Prepare your input files:**
   Place your Jira XML export and raw attachments into the `input/` directory based on the paths configured in `jira_parser/config.py`:
   - XML Export: `input/xml/export.xml`
   - Attachments: `input/attachments/`

### Build

Run the main script to generate the HTML pages:
```bash
poetry run python main.py
```
*(Or enter the shell using `poetry shell` and run `python main.py`).*

The generated static HTML archive will be output to the `output/` directory by default.

---

## 2. Generating the Search Index (Pagefind)

To enable global search, you must generate a search index using Pagefind after the static HTML archive has been built. 

> **⚠️ IMPORTANT:** Generating the search index for a large Jira archive is extremely resource-intensive. **Pagefind requires up to 32GB of memory (RAM or page file / swap space)** to successfully generate the search index. Ensure the machine running this step has sufficient memory allocated.

### Configuration

The Pagefind configuration is located at `conf/pagefind/pagefind.yml`. 

By default, the `site` parameter in the config file is set to `/srv/jira-archive`, which assumes you have moved the generated archive to that directory on your VM. If you are running this locally, you may need to temporarily change `site` to `"./output"` (or your respective output directory).

### Run Pagefind

Run the Pagefind binary and pass the configuration file:

```bash
pagefind --config conf/pagefind/pagefind.yml
```

Pagefind will crawl the `.html` files, build the index, and output the required search UI bundles (CSS, JS, and WebAssembly) into the archive. Once this is complete, the search bar on the master index page will be fully functional.
