"""Console output that cannot derail task state on legacy encodings."""
import sys

def safe_print(message, *, stream=None):
    """Use the configured encoding, escaping only unrepresentable characters."""
    stream = sys.stdout if stream is None else stream
    if stream is None:
        return
    text = str(message)
    try:
        print(text, file=stream)
    except UnicodeEncodeError:
        encoding = getattr(stream, "encoding", None) or "ascii"
        print(text.encode(encoding, errors="backslashreplace").decode(encoding),
              file=stream)
