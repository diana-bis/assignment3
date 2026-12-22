---
name: course-lookup
description: Find direct prerequisites for a university course in the local catalog.
---

# Course lookup

Lookup tool: prerequisites

1. Mark the lookup and save task in progress with write_todos.
2. Invoke the lookup tool above with the course ID from the question.
3. Save the tool's JSON unchanged to /answer.json with write_file. An unknown
   course has null prerequisites. An empty list means a known course has none.
4. Mark the task completed and return the saved JSON.
