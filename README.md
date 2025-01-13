# ASTRA Benchmark

## Overview

This project is designed to benchmark various multi-file questions using different models. It automates the process of downloading project files, generating solutions using a model, updating project files with the solutions, running tests in Docker containers, and capturing the test results.

## Evaluation Pipeline
![Image](assets/evaluation.jpg)


## Requirements

- Python 3.11+
- Docker version 4.37.1+
- OpenAI API key 
- pip for installing Python packages

## Installation

1. Clone the repository:
    ```sh
    git clone https://github.com/interviewstreet/astra-benchmark.git
    cd astra-benchmark
    ```

2. Install the required Python packages:
    ```sh
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    ```

3. Ensure Docker is installed and running on your system.

4. Create a `.env` file in the root directory and add your OpenAI API key:
    ```env
    OPENAI_API_KEY=your_openai_api_key
    GOOGLE_API_KEY=your_google_api_key
    AWS_REGION=your_aws_region
    AWS_PROFILE=your_aws_profile
    ```

5. Make sure access to the Claude model in AWS Bedrock is enabled before accessing it.

## Usage

> **WARNING**
> Running this evaluation harness can be resource intensive. For optimal performance, we recommend running the evaluation harness
> on a machine with at least 16GB of RAM and 8 CPU cores. To optimize performance, you may need to experiment with the number of
> workers attribute in the `project_questions_harness.py` script. If using Docker Desktop, ensure your virtual disk space is 
> increased to approximately 120GB of free storage. We recommend using around 2-4 workers.

> **NOTE:**
> The `project_questions.csv` file should be placed in the root directory. It is already present in the repo.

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
   
2. Run the main script:
    ```sh
    python3 project_questions_harness.py
    ```

3. Follow the prompts to enter the model name, number of iterations, question IDs and the response format (json or xml). We would recommend using XML format. 

4. The script will run the benchmarking process for each question and while the benchmarking is running, the partial results will be stored in `output_csv/<model>/partial_output/project_questions_output_iteration_<k>_<timestamp>.csv` file.

5. Once the iteration is completed the result is saved in the `output_csv/<model>/project_questions_output_iteration_<k>_<model_response_format>_<timestamp>.csv` file.

6. To calculate the final pass@k results, run the following command after all the iterations are completed:
    ```sh
    python3 calculate_pass_k_results.py
    ```
   
7. The final pass@k results will be saved in the `output_csv/pass_k_results/<model>/pass_k_results_<model>_<pass_k>.csv` file.


## Old JSON Prompt
```
Complete the {sub_type} project. Provide me the response in json format in a json code block: 
{{"<relative_path>/file_name_1": "file_content_1", "<relative_path>/file_name_2": "file_content_2"}} 
only for the required files needed to solve the problem. 
Do not provide any additional instructions. 
Provide the relative file path as a key in json object just like how it is provided in the attached files in prompt. 
\nProblem Statement:{problem_description}\n\nProject Files: {files}
```

## New JSON Prompt
```
Complete the {sub_type} project. Follow these instructions carefully:
1. Provide your complete response within a JSON code block, like this:
```json {{"<relative_path>/file_name_1": "file_content_1", "<relative_path>/file_name_2": "file_content_2"}}```
2. Include only the required files needed to solve the problem and do not provide any additional instructions or 
explanations outside the JSON code block.
3.Verify that the resulting JSON is always parsable.
4. Format your response as a JSON object with the following structure:
    - Keys: Relative file paths (e.g., "<relative_path>/file_name")
    - Values: File content as a string.
5. Ensure that the file content is properly escaped for JSON formatting. However, do not escape the characters required 
by the code syntax in the file content, such as \'#\', \'$\'.
6. Always escape line breaks and tabs in file content.

Problem Statement:{problem_description}

Project Files: {files}
```

### XML Prompt
```
Complete the {sub_type} project. Provide me the response in xml format in a xml code block only for the required files 
needed to solve the problem.
Format:

<files>
    <file>
        <path>relative/path/to/file_1</path>
        <content><![CDATA[ // This is file_content_1 ]]></content>
    </file>
    <file>
        <path>relative/path/to/file_2</path>
        <content><![CDATA[ //This is file_content_2 ]]</content>
    </file>
</files>

Do not provide any additional instructions.
Provide the relative file path in xml object just like how it is provided in the attached files in prompt.
Ensure that the xml is properly escaped wherever it is required, and verify that the XML format is always well formed.

Problem Statement:{problem_description}

Project Files: {files}
```

## Supported Models
1. `gpt-4o`
2. `o1-preview`
3. `claude-3.5-sonnet`
4. `gemini-1.5-pro`
5. `o1`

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

## Standard Deviation Calculation
Standard deviation is a crucial metric for understanding the consistency and reliability of a model's performance. It measures the amount of variation or dispersion of test case scores from the average score. A low standard deviation indicates consistent performance, while a high standard deviation suggests variability in performance.

Formula used:

```aiignore
The score for each solution i of problem j is:

Score(i,j) = p(i,j) / T(j)

For each problem j, the Standard Deviation of scores across k solutions is:

SD(j) = sqrt((1/k) * Σ(i=1 to k) (Score(i,j) - Average_Score(j))²)

Where:

Average_Score(j) = (1/k) * Σ(i=1 to k) Score(i,j)

is the average score for problem j.

The Average Standard Deviation across all N problems is:

Average_Standard_Deviation = (1/N) * Σ(j=1 to N) SD(j)
```



