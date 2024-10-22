# Project Questions Benchmarking

## Overview

This project is designed to benchmark various project questions using different models. It automates the process of downloading project files, generating solutions using a model, updating project files with the solutions, running tests in Docker containers, and capturing the test results.

## Requirements

- Python 3.8+
- Docker
- OpenAI API key 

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

3. Set the OpenAI API key as an environment variable in .env file:

4. Ensure Docker is installed and running on your system.

## Usage

1. Prepare the input CSV files:
    - `project_questions.csv`: Contains the project questions.

2. Run the main script:
    ```sh
    python3 project_questions_harness.py
    ```

3. Follow the prompts to enter the model name and pass@k value.

## File Structure

- `project_questions_harness.py`: Main script to run the benchmarking process.
- `requirements.txt`: Lists the required Python packages.
- `README.md`: This file.
- `project_questions.csv`: Contains the project questions.

## Functions

### `project_questions_harness.py`

- `download_docker_image(project_type)`: Downloads the Docker image for the given project type.
- `run_docker_container(image_name, project_path, container_name)`: Runs a Docker container with the specified image and project path.
- `clean_up(container_name, project_path)`: Cleans up the Docker container and project directory.
- `run_project_tests(container, test_command)`: Runs the project tests in the Docker container.
- `json_parser(code_text)`: Parses JSON content from a code block.
- `download_project_files(question_id, project_url)`: Downloads and extracts project files from a URL.
- `parse_project_files(question_id)`: Parses project files and returns their content in JSON format.
- `get_model_response(model, sub_type, problem_description, files)`: Gets the model response for the given problem description and project files.
- `update_project_files(question_id, solution_files)`: Updates the project files with the solution files.
- `main()`: Main function to execute the project questions harness.
