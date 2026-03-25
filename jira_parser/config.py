import os

XML_FILE = "./input/xml/export-202603051532.xml"
OUTPUT_DIR = "./output/"
ATTACHMENTS_RAW_DIR = "./input/attachments/"

BROWSE_DIR = os.path.join(OUTPUT_DIR, "jira", "browse")
SECURE_DIR = os.path.join(OUTPUT_DIR, "jira", "secure")
ATTACH_DIR = os.path.join(SECURE_DIR, "attachments")

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates")
