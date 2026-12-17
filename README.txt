LinkedIn discovery selector regex fix

Replace src/discovery.py with this file.
Fixes the digit regex so Groq answers such as '2' are parsed correctly, and restores actual newlines in the selection prompt.
