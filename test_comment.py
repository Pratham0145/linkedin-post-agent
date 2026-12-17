
from dotenv import load_dotenv
load_dotenv()

from src.linkedin import add_comment

post_urn = "urn:li:share:7538510650894069760"

source = "Source: https://docs.n8n.io/changelog/"

try:
    add_comment(post_urn, source)
    print("SUCCESS: Source comment added!")

except Exception as error:
    print("COMMENT ERROR:")
    print(error)
