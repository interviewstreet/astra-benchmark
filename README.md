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

1. Prepare the `project_questions_v3.csv` file with the following columns:
    - `id`: Unique identifier for the question
    - `name`: Name of the project
    - `type`: Type of the project
    - `problem_statement`: Description of the problem
    - `project_url`: URL to download the project files
    - `sub_type`: Sub-type of the project (e.g., `nodejs`, `python`)
    - `test_command`: Command to run the tests
    - `testcases`: List of test cases
    - `testcase_files`: List of test case files
   > Note - The `project_questions_v3.csv` file should be placed in the root directory. It is already present in the repo.
   
2. Run the main script:
    ```sh
    python3 project_questions_harness.py
    ```

3. Follow the prompts to enter the model name and pass@k value.


## Output

The script will create output directories and save the results in CSV files:

- `output_csv/<model>/project_questions_output_pass_<k>_<timestamp>.csv`: Contains the results for each pass@k iteration.
- `output_csv/pass_k_results/<model>/pass_k_results_<model>_<timestamp>.csv`: Contains the final pass@k results


## Functions

### `benchmark_question(row, model, pass_k)`

Benchmarks a single question by downloading project files, generating solutions, running tests, and analyzing results.

### `download_docker_image(project_type)`

Downloads the Docker image for the given project type.

### `run_docker_container(image_name, project_path, container_name)`

Runs a Docker container with the specified image and project path.

### `clean_up(container_name, project_path)`

Cleans up the Docker container and project directory.

### `run_project_tests(container, test_command)`

Runs the project tests in the Docker container.

### `parse_test_result(file_path)`

Parses the test result XML file and counts the passed test cases.

### `analyze_test_case_files(question_id, testcases, file_names)`

Analyzes the test case files and returns the number of passed test cases.

### `json_parser(code_text)`

Parses JSON content from a code block.

### `download_project_files(question_id, project_url, retries=3)`

Downloads and extracts project files from a URL, with retry and integrity checks.

### `parse_project_files(question_id)`

Parses project files and returns their content in JSON format.

### `get_model_response(model, sub_type, problem_description, files)`

Gets the model response for the given problem description and project files.

### `update_project_files(question_id, solution_files)`

Updates the project files with the solution files.

### `create_output_directories(model)`

Creates the output directories if they don't exist.
