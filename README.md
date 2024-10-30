# Project Questions Benchmarking

## Overview

This project is designed to benchmark various project questions using different models. It automates the process of downloading project files, generating solutions using a model, updating project files with the solutions, running tests in Docker containers, and capturing the test results.

## Requirements

- Python 3.8+
- Docker
- OpenAI API key 
- pip for installing Python packages

## Installation

1. Clone the repository:
    ```sh
    git clone https://github.com/interviewstreet/llm-benchmark.git
    cd llm-benchmark
    ```

2. Install the required Python packages:
    ```sh
    pip install -r requirements.txt
    ```

3. Ensure Docker is installed and running on your system.

4. Create a `.env` file in the root directory and add your OpenAI API key:
    ```env
    OPENAI_API_KEY=your_openai_api_key
    ```

## Usage

1. Prepare the `project_questions.csv` file with the following columns:
    - `id`: Unique identifier for the question
    - `name`: Name of the project
    - `type`: Type of the project
    - `problem_statement`: Description of the problem
    - `project_url`: URL to download the project files
    - `sub_type`: Sub-type of the project (e.g., `nodejs`, `python`)
    - `test_command`: Command to run the tests
    - `testcases`: List of test cases
    - `testcase_files`: List of test case files
    - `total_testcases`: Total number of test cases
   > Note - The `project_questions.csv` file should be placed in the root directory. It is already present in the repo.
   
2. Run the main script:
    ```sh
    python3 project_questions_harness.py
    ```

3. Follow the prompts to enter the model name and the number of iterations.

4. The script will run the benchmarking process for each question and while the benchmarking is running, the partial results will be stored in `output_csv/<model>/partial_output/project_questions_output_iteration_<k>_<timestamp>.csv` file.

5. Once the iteration is completed the result is saved in the `output_csv/<model>/project_questions_output_iteration_<k>_<timestamp>.csv` file.

6. To calculate the final pass@k results, run the following command after all the iterations are completed:
    ```sh
    python3 calculate_pass_k_results.py
    ```
   
7. The final pass@k results will be saved in the `output_csv/pass_k_results/<model>/pass_k_results_<model>_<pass_k>.csv` file.


## Prompt
```
Complete the {sub_type} project. Provide me the response in json format in a json code block: 
{{"<relative_path>/file_name_1": "file_content_1", "<relative_path>/file_name_2": "file_content_2"}} 
only for the required files needed to solve the problem. 
Do not provide any additional instructions. 
Provide the relative file path as a key in json object just like how it is provided in the attached files in prompt. 
\nProblem Statement:{problem_description}\n\nProject Files: {files}
```

## Pass@K Calculation

Pass@k is a metric used to evaluate the performance of a large language model (LLM) by calculating the probability that at least one out of the top
k generated attempts for a given task is correct.

Formula used:

```
1 - (1 - series.sum() / k) ** k
```

series.sum() represents the total count of successful (correct) outputs across the attempts for a task.
k is the number of top attempts being evaluated (e.g., pass@1, pass@5).


## Pass@1 Calculation for different values of k
Pass@1 is a metric that measures the success rate of a model by calculating the proportion of tasks for which the first attempt is correct.

Formula used:

```
series.sum() / k
```


