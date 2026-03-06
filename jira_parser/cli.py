import sys

from .config import OUTPUT_DIR, XML_FILE
from .parser import parse_jira_xml
from .renderer import generate_html, generate_master_index
from .utils import setup_directories


def main():
    if "--index-only" in sys.argv:
        generate_master_index(XML_FILE)
    elif "--issue" in sys.argv:
        idx = sys.argv.index("--issue")
        if idx + 1 >= len(sys.argv):
            print("Usage: python main.py --issue KEY  (e.g. --issue HMM-18357)")
            sys.exit(1)
        setup_directories()
        data = parse_jira_xml(XML_FILE)
        generate_html(*data, issue_filter=sys.argv[idx + 1])
        print("Done! Issue page regenerated.")
    else:
        setup_directories()
        data = parse_jira_xml(XML_FILE)
        generate_html(*data)
        print(f"Done! 100% Data Extraction complete. Archive is ready in '{OUTPUT_DIR}'.")
