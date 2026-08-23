 # Prompt Engineering Concepts — CSE 491 Homework 1

In this homework, I learned that the way a prompt is written can affect the AI’s behavior and the type of response it gives. While building the multi-expert resume assistant, I tried three prompt engineering concepts: role prompting, few-shot prompting, and structured output with explicit instructions.

## 1. Role Prompting

The first concept I used was role prompting. I gave each AI expert a different role based on the task it needed to complete.

The system had four roles:

- Database Read Expert
- Database Write Expert
- Content Expert
- Orchestrator

The Database Read Expert was responsible for reading information from the database and generating SQL `SELECT` queries. The Database Write Expert generated Python code to add or update information in the database. The Content Expert answered general questions about the resume. The Orchestrator decided which expert should handle the user’s request.

I tested this concept by asking:

`How long did they work at Al-Aqsa University?`

The Orchestrator understood that the answer required information from the database, so it selected the Database Read Expert. The expert then generated a SQL query to retrieve the start and end dates.

### Effectiveness

I found role prompting effective because it divided the work between the experts. Each expert had one clear responsibility instead of asking one AI assistant to handle every type of task.

This made the system easier to understand and helped the Orchestrator choose the correct expert. For example, database questions were sent to the Database Read Expert, while questions about the resume content were sent to the Content Expert.

## 2. Few-Shot Prompting

The second concept I used was few-shot prompting. This means that I added examples inside the prompts to show the AI what kind of response I expected.

For example, the Database Read Expert received an example showing how to change a question about work duration into a SQL query.

The Orchestrator also received an example showing how to handle a request that needed more than one expert.

I tested this concept with the following request:

`Does she know TensorFlow? If not, add it to the Smart Fashion Store experience.`

The Orchestrator divided the request into two steps. First, it called the Database Read Expert to check whether TensorFlow already existed. Then, it called the Database Write Expert to add TensorFlow when it was not found.

### Effectiveness

Few-shot prompting was useful because the examples showed the AI the expected format and order of the steps.

Without examples, the Orchestrator might return a normal written answer instead of a list of expert calls. The example helped it understand that it needed to call the Database Read Expert first and the Database Write Expert second.

This made compound requests more organized and helped the experts work together correctly.

## 3. Structured Output and Explicit Instructions

The third concept I used was structured output with explicit instructions.

I gave each expert clear instructions about the exact format of its response.

The Database Read Expert was instructed to return only one valid SQLite `SELECT` query without markdown or extra explanation.

The Database Write Expert was instructed to return executable Python code and save the final result in a variable called `outcome`.

The Orchestrator was instructed to return a Python list containing the expert calls and to use only the allowed expert names.

I tested the Database Write Expert with this request:

`Add PyTorch as a skill to the Artificial Intelligence & Machine Learning experience.`

The expert generated Python code that checked whether PyTorch already existed. When it was not found, the code added it to the skills table. PyTorch then appeared on the resume page and remained there after refreshing the page.

I also tested the system by adding a graduation project to the Full-Stack Web Developer position. The project was added to the database and appeared on the resume page.

### Effectiveness

Structured output was important because the application directly used the AI’s response.

The SQL query was executed on the database, the Python code was executed to update the database, and the Orchestrator’s list was processed to run the experts in order.

Clear instructions helped reduce extra text and made the AI’s responses easier for the program to use.

I also noticed that long or complicated prompts can sometimes cause problems. One long request for adding the graduation project caused the Orchestrator to return a plan that could not be processed. After making the request shorter and clearer, it worked better.

## Conclusion

From this homework, I learned that prompt engineering is not only about asking the AI a question. The prompt should also give the AI a clear role, examples of the expected behavior, and a specific output format.

Role prompting helped separate the responsibilities of the experts. Few-shot prompting helped the AI understand the expected response and order of steps. Structured output and explicit instructions made the responses easier for the application to process.

These three concepts made the multi-expert system more organized and reliable. I also learned that clear and simple prompts usually work better than long or complicated ones.