from strands import Agent, tool
from strands.models import OllamaModel
from strands_tools import calculator, current_time


@tool
def letter_counter(word: str, letter: str) -> int:
    """
    Count occurrences of a specific letter in a word.

    Args:
        word (str): The input word to search in
        letter (str): The specific letter to count

    Returns:
        int: The number of occurrences of the letter in the word
    """
    if not isinstance(word, str) or not isinstance(letter, str):
        return 0

    if len(letter) != 1:
        raise ValueError("The 'letter' parameter must be a single character")

    return word.lower().count(letter.lower())


model = OllamaModel(
    host="http://localhost:11434",
    model_id="qwen2.5:7b",
)

agent = Agent(
    model=model,
    tools=[letter_counter],
)

message = """
I have 1 requests:

1. How many vowels are in "reconciliation"?
"""

agent(message)