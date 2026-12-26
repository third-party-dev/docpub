# Write your first note

Record a short observation and give it a consistent label. Keep the location
in the observation so another person can interpret it later.

![A field observation becomes a note with a topic label](../assets/note-flow.svg)

```python
from field_notes import Note

note = Note("First frost at the north gate", "Weather")
print(note.label())  # weather: First frost at the north gate
```

Read the [label format](../reference.html#label-format) for another example,
or see the [Note API](api:field_notes.Note) for the constructor and methods.
