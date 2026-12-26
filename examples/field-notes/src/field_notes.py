"""Label short observations for a field notebook."""


class Note:
    """An observation and its topic."""

    def __init__(self, observation: str, topic: str):
        """Record an observation under a topic."""
        self.observation = observation
        """The original observation text."""
        self.topic = topic
        """The label prefix before normalization."""

    def label(self) -> str:
        """Return the lowercase topic followed by the observation."""
        topic = self.topic.strip().lower()
        return f"{topic}: {self.observation}"
