import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# The server reads this once, when it is imported.
os.environ["STAFF_LOGINS"] = "asha:right, ravi:with:colon, nopassword:, :noname"
