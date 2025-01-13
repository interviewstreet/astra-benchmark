import json
import re
import requests
import zipfile
import pandas as pd
import os
import docker
import docker.errors
import shutil
import time
import logging
import boto3
import xml.etree.ElementTree as ET
from dotenv import load_dotenv
from concurrent.futures import ProcessPoolExecutor, as_completed

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")
google_api_key = os.getenv("GOOGLE_API_KEY")
if os.getenv("AWS_REGION") is not None and os.getenv("AWS_PROFILE") is not None:
    aws_region = os.getenv("AWS_REGION")
    aws_profile = os.getenv("AWS_PROFILE")
    session = boto3.Session(region_name=aws_region, profile_name=aws_profile)
    bedrock_client = session.client("bedrock-runtime")

docker_images = {
    "angularjs": "cypress/browsers:node12.19.0-chrome86-ff82",
    "angularjs_vm": "cypress/browsers:node12.19.0-chrome86-ff82",
    "dotnet6_0": "mcr.microsoft.com/dotnet/sdk:6.0",
    "java17_0__maven": "maven:3.8.7-openjdk-18",
    "java_spring_boot": "maven:3.8.7-openjdk-18",
    "jupyter": "jupyter/base-notebook",
    "nodejs18_15": "node:18.15",
    "nodejs18_15__reactjs": "node:18.15",
    "python3_11__django": "python:3.11",
    "reactjs": "node:16",
    "reactjs14_vm": "node:14",
    "reactjs_vm": "node:16",
    "ruby3_2__rails": "ruby:3.2.2",
}

allowed_file_extensions = [
    ".js",
    ".ts",
    ".html",
    ".css",
    ".java",
    ".py",
    ".rb",
    ".cs",
    ".ipynb",
    ".jsx",
    ".tsx",
    ".scss" ".html.erb",
]

excluded_dirs = [
    "node_modules",
    "vendor",
    "venv",
    "env",
    ".venv",
    ".env",
    "build",
    "dist",
    "public",
    "m2",
    "lib",
]

gpt_models = ["gpt-4o", "o1-preview", "o1"]
gemini_models = ["gemini-1.5-pro"]
bedrock_models = {"claude-3.5-sonnet": "us.anthropic.claude-3-5-sonnet-20241022-v2:0"}


def create_output_directories(model):
    """
    Create the output directories if they don't exist.
    """
    if not os.path.exists("output_csv"):
        os.makedirs("output_csv")

    if not os.path.exists(f"output_csv/{model}"):
        os.makedirs(f"output_csv/{model}")

    if not os.path.exists(f"output_csv/{model}/partial_output"):
        os.makedirs(f"output_csv/{model}/partial_output")


def download_project_files(question_id, project_url, retries=3):
    """
    Download and extract project files from a URL, with retry and integrity checks.

    Args:
        question_id (str): The ID of the question.
        project_url (str): The URL to download the project files from.
        retries (int): The number of retry attempts in case of failure (default: 3).
    """
    url = project_url
    file_name = url.split("/")[-1]
    attempt = 0
    success = False

    while attempt < retries and not success:
        try:
            logging.info(
                f"Downloading project files for question_id: {question_id} (attempt {attempt + 1})"
            )
            response = requests.get(url)
            with open(file_name, "wb") as file:
                file.write(response.content)

            # Check and extract the zip file
            with zipfile.ZipFile(file_name, "r") as zip_ref:
                # Check if the zip file is valid
                bad_file = zip_ref.testzip()
                if bad_file:
                    raise zipfile.BadZipFile(f"Corrupted file found: {bad_file}")

                # Create solutions directory if it doesn't exist, and extract files
                os.makedirs(f"solutions", exist_ok=True)
                extract_dir = f"solutions/{question_id}"

                if os.path.exists(extract_dir):
                    logging.info(
                        f"Directory already exists at {extract_dir}, deleting and recreating it."
                    )
                    shutil.rmtree(extract_dir)  # Remove existing directory

                zip_ref.extractall(extract_dir)
                print(f"Project files fetched and saved at {extract_dir}")

            # Remove the downloaded zip file after successful extraction
            os.remove(file_name)
            success = True

        except zipfile.BadZipFile as e:
            logging.error(f"Error: {e}. The file seems corrupted. Retrying...")
            attempt += 1
            os.remove(file_name)  # Remove corrupted zip file before retrying

        except Exception as e:
            logging.error(
                f"Unexpected error during download or extraction for question_id {question_id}: {e}"
            )
            attempt += 1
            if os.path.exists(file_name):
                os.remove(file_name)  # Clean up the zip file if it exists

    if not success:
        raise Exception(
            f"Failed to download and extract project files for question_id {question_id} after {retries} attempts."
        )

    # Set full permissions (777) recursively for all files and directories
    for root, dirs, files in os.walk(f"solutions/{question_id}"):
        for d in dirs:
            os.chmod(os.path.join(root, d), 0o777)  # Full permissions for directories
        for f in files:
            os.chmod(os.path.join(root, f), 0o777)  # Full permissions for files


def parse_project_files(question_id):
    """
    Parse project files and return their content in JSON format.

    Args:
        question_id (str): The ID of the question.

    Returns:
        str: The JSON string containing file names and their content.
    """
    path = f"solutions/{question_id}"
    final_files = {}
    # read the files in the directory and store in a dictionary with file name as key and content as value
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in excluded_dirs]  # Exclude directories
        for file_name in files:
            file_name = os.path.join(root, file_name)
            with open(file_name, "r") as f:
                if any(file_name.endswith(ext) for ext in allowed_file_extensions):
                    final_files[file_name] = f.read()

    final_files = json.dumps(final_files)
    return final_files


def generate_prompt(sub_type, problem_description, files, model_response_format):
    prompt = (
        open("prompts/json_prompt.txt", "r").read()
        if model_response_format == "json"
        else open("prompts/xml_prompt.txt", "r").read()
    )
    prompt = prompt.format(
        sub_type=sub_type, problem_description=problem_description, files=files
    )
    return prompt


def get_bedrock_response(
    model, sub_type, problem_description, files, model_response_format, retries=0
):
    """
    Get the response for the given problem description and project files from Bedrock Model.

    Args:
        model (str): The name of the model.
        sub_type (str): The type of the project.
        problem_description (str): The description of the problem.
        files (str): The JSON string containing project files.
        model_response_format (str): The format of the model response.
        retries (int): The number of retry attempts in case of failure (default: 0).

    Returns:
        str: The response from the model.
    """
    global bedrock_client
    if retries > 2:
        logging.error(f"Failed to get model response after {retries} attempts.")
        return ""
    prompt = generate_prompt(
        sub_type, problem_description, files, model_response_format
    )
    # print(f"Prompt: {prompt}")
    try:
        response = bedrock_client.converse(
            modelId=model,
            messages=[
                {"role": "user", "content": [{"text": f"{prompt}"}]},
            ],
        )
        if response.get("ResponseMetadata").get("HTTPStatusCode") == 200:
            return response.get("output").get("message").get("content")[0].get("text")
        else:
            logging.error(
                f"Error in bedrock_response: Model Name: {model}, Status Code: {response.status_code}, Response: {response.text}"
            )
            return get_bedrock_response(
                model,
                sub_type,
                problem_description,
                files,
                model_response_format,
                retries + 1,
            )
    except Exception as e:
        logging.error(f"Error in bedrock_response: {e}")
        return get_bedrock_response(
            model,
            sub_type,
            problem_description,
            files,
            model_response_format,
            retries + 1,
        )


def get_gemini_response(
    model,
    sub_type,
    problem_description,
    files,
    model_response_format,
    retries=0,
    api_key=None,
):
    """
    Get the response for the given problem description and project files from Gemini Model.

    Args:
        model (str): The name of the model.
        sub_type (str): The type of the project.
        problem_description (str): The description of the problem.
        files (str): The JSON string containing project files.
        model_response_format (str): The format of the model response.
        retries (int): The number of retry attempts in case of failure (default: 0).
        api_key (str): The API key for the Gemini model.

    Returns:
        str: The response from the model.
    """
    if retries > 2:
        logging.error(f"Failed to get model response after {retries} attempts.")
        return ""
    prompt = generate_prompt(
        sub_type, problem_description, files, model_response_format
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    try:
        response = requests.post(url, headers=headers, data=json.dumps(payload))

        if response.status_code == 200:
            response = response.json()

            return response["candidates"][0]["content"]["parts"][0]["text"]
        else:
            logging.error(
                f"Error in gemini model_response: Model Name: {model}, Status Code: {response.status_code}, Response: {response.text}"
            )
            return get_gemini_response(
                model,
                sub_type,
                problem_description,
                files,
                model_response_format,
                retries + 1,
                api_key,
            )
    except Exception as e:
        logging.error(f"Failed to get model response: {e}")
        return get_gemini_response(
            model,
            sub_type,
            problem_description,
            files,
            model_response_format,
            retries + 1,
            api_key,
        )


def get_gpt_response(
    model, sub_type, problem_description, files, model_response_format, retries=0
):
    """
    Get the model response for the given problem description and project files.

    Args:
        model (str): The name of the model.
        sub_type (str): The type of the project.
        problem_description (str): The description of the problem.
        files (str): The JSON string containing project files.
        model_response_format (str): The format of the model response.
        retries (int): The number of retry attempts in case of failure (default: 0).

    Returns:
        str: The response from the model.
    """
    if retries > 2:
        logging.error(f"Failed to get model response after {retries} attempts.")
        return ""

    prompt = generate_prompt(
        sub_type, problem_description, files, model_response_format
    )
    # print(f"Prompt: {prompt}")
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    payload = {"model": model, "messages": [{"role": "user", "content": f"{prompt}"}]}

    try:
        response = requests.post(url, headers=headers, data=json.dumps(payload))

        if response.status_code == 200:
            response = response.json()
            # print(f"Response: {response['choices'][0]['message']['content']}")
            return response["choices"][0]["message"]["content"]
        else:
            logging.error(
                f"Error in model_response: Model Name: {model}, Status Code: {response.status_code}, Response: {response.text}"
            )
            return get_gpt_response(
                model,
                sub_type,
                problem_description,
                files,
                model_response_format,
                retries + 1,
            )
    except Exception as e:
        logging.error(f"Error in model_response: {e}, Retrying...")
        return get_gpt_response(
            model,
            sub_type,
            problem_description,
            files,
            model_response_format,
            retries + 1,
        )


def handle_json_parse_error(json_text):
    json_text = (
        json_text.replace("\$", "$")
        .replace("\#", "#")
        .replace("\\n", "\n")
        .replace("\\t", "\t")
        .replace("\\r", "\r")
    )
    return json_text


def json_parser(code_text: str):
    """
    Parse JSON content from a code block.

    Args:
        code_text (str): The code text containing JSON content.

    Returns:
        dict: The parsed JSON content.
    """
    pattern = r"```[a-zA-Z]+(.*?)```"
    match = re.search(pattern, code_text, re.DOTALL)
    # If json blocks are found, return them; otherwise, return an empty json
    if match:
        json_text = match.group(1).strip()
    else:
        json_text = code_text.strip()

    try:
        return json.loads(json_text)
    except Exception as e:
        try:
            json_text = json.loads(handle_json_parse_error(json_text))
            return json_text
        except Exception as e:
            raise Exception(f"Error in json_parser: {e}")


def xml_parser(code_text: str):
    """
    Parse XML content from a code block.

    Args:
        code_text (str): The code text containing XML content.

    Returns:
        dict: The parsed XML content.
    """
    pattern = r"```[a-zA-Z]+(.*?)```"
    match = re.search(pattern, code_text, re.DOTALL)
    result = {}
    if match:
        xml_text = match.group(1).strip()
    else:
        xml_text = code_text.strip()
    try:
        root = ET.fromstring(xml_text)
        for file_element in root.findall("file"):
            # Extract <path> and <content> values
            path = file_element.find("path").text
            content = file_element.find("content").text
            result[path] = content
        return result
    except Exception as e:
        raise Exception(f"Error in xml_parser: {e}")


def update_project_files(question_id, solution_files):
    """
    Update the project files with the solution files.

    Args:
        question_id (str): The ID of the question.
        solution_files (dict): The dictionary containing file paths and their content.
    """
    path = f"solutions/{question_id}"
    try:
        for key, value in solution_files.items():
            file_content = value
            if path not in key:
                file_path = os.path.join(path, key)
            else:
                file_path = key
            try:
                with open(file_path, "w") as f:
                    f.write(file_content)
            except FileNotFoundError as e:
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, "w") as f:
                    f.write(file_content)
    except Exception as e:
        logging.error(f"Error in update_project_files: {e}")
        raise Exception(f"Error in update_project_files: {e}")


def download_docker_image(project_type, retries=3):
    """
    Download the Docker image for the given project type.

    Args:
        project_type (str): The type of the project.
        retries (int): The number of retry attempts in case of failure (default: 3).

    Returns:
        str: The name of the Docker image if successful, None otherwise.
    """

    if project_type not in docker_images:
        raise Exception(f"Unknown project type: {project_type}")

    image_name = docker_images[project_type]
    attempt = 0
    success = False

    while attempt < retries and not success:
        try:
            client = docker.from_env()
            logging.info(
                f"Pulling Docker image: {image_name}, (attempt: {attempt + 1})"
            )
            client.images.pull(image_name)
            logging.info(f"Successfully downloaded {image_name}")
            success = True
            return image_name
        except docker.errors.APIError as e:
            logging.error(f"Error pulling Docker image {image_name}: {e}, Retrying...")
            attempt += 1

    if not success:
        raise Exception(
            f"Failed to download Docker image {image_name} after {retries} attempts."
        )


def run_docker_container(image_name, project_path, container_name):
    """
    Run a Docker container with the specified image and project path.

    Args:
        image_name (str): The name of the Docker image.
        project_path (str): The path to the project directory.
        container_name (str): The name of the Docker container.

    Returns:
        docker.models.containers.Container: The Docker container object if successful, empty string otherwise.
    """
    client = docker.from_env()
    try:
        # Check if the container with the same name already exists
        existing_container = client.containers.get(container_name)
        return existing_container
    except docker.errors.NotFound:
        # If the container doesn't exist, run the docker container with the project path mounted
        logging.info(f"Running Docker container: {image_name}")
        container = client.containers.run(
            image_name,
            command="/bin/bash",
            detach=True,
            volumes={project_path: {"bind": "/app", "mode": "rw"}},
            working_dir="/app",
            tty=True,
            name=container_name,
            user=1000 if "cypress" in image_name else "root",
        )
        logging.info(f"Container: {container.id} started successfully")
        return container
    except docker.errors.APIError as e:
        raise Exception(f"Error running Docker container {image_name}: {e}")


def run_project_tests(container, test_command):
    """
    Run the project tests in the Docker container.

    Args:
        container (docker.models.containers.Container): The Docker container object.
        test_command (str): The command to run the tests.

    Returns:
        str: The output of the test command.
    """
    try:
        test_commands = [cmd.strip() for cmd in test_command.split("&&")]
        test_outputs = []
        for cmd in test_commands:
            logging.info(f"Running project tests: {cmd}")
            exit_code, output = container.exec_run(f"/bin/bash -c '{cmd}'")
            # print(f"Project tests output: {output.decode()}")
            test_outputs.append(output.decode())
            if exit_code != 0:
                logging.error(f"Failure while running project tests: {output.decode()}")
                return output.decode()

        logging.info("Project tests ran successfully")
        return "\n\n".join(test_outputs)
    except docker.errors.APIError as e:
        raise Exception(f"Error running project tests: {e}")


def parse_test_result(file_path):
    passed_testcases = 0
    # Check if the file exists
    if not os.path.exists(file_path):
        return 0

    # Check if the file is empty
    if os.path.getsize(file_path) == 0:
        print(f"File {file_path} is empty.")
        return 0

    try:
        tree = ET.parse(file_path)
        root = tree.getroot()
    except ET.ParseError as e:
        logging.error(f"Error parsing XML file {file_path}: {e}")
        return 0

    for testcase in root.iter("testcase"):
        failure = testcase.find("failure")
        error = testcase.find("error")

        if failure is None and error is None:
            passed_testcases += 1

    return passed_testcases


def analyze_test_case_files(question_id, file_names):
    source_folder = f"solutions/{question_id}"
    total_testcases_passed = 0

    file_names = eval(file_names)

    for root, dirs, files in os.walk(source_folder):
        dirs[:] = [d for d in dirs if d not in excluded_dirs]
        for file_name in file_names:
            if file_name in files:
                source_file_path = os.path.join(root, file_name)
                total_testcases_passed += parse_test_result(source_file_path)

    return total_testcases_passed


def clean_up(container_name, project_path):
    """
    Clean up the Docker container and project directory.

    Args:
        container_name (str): The name of the Docker container.
        project_path (str): The path to the project directory.
    """
    client = docker.from_env()
    try:
        container = client.containers.get(container_name)
        container.stop()
        container.remove()
        logging.info(f"Container: {container_name} removed successfully")

    except docker.errors.NotFound:
        logging.error(f"Container: {container_name} not found")
    except docker.errors.APIError as e:
        logging.error(f"Error cleaning up Docker container {container_name}: {e}")
    finally:
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
            logging.info(f"Project directory: {project_path} removed successfully")


def benchmark_question(row, model, iteration, model_response_format):
    question_id = row["id"]

    logging.info(
        f"Starting benchmarking for question_id: {question_id}, Iteration: {iteration}"
    )
    try:
        logging.info(
            f"Step 1: Downloading the project files for question_id: {question_id}"
        )
        download_project_files(question_id, row["project_url"])

        logging.info(
            f"Step 2: Parsing the project files for question_id: {question_id}"
        )
        files = parse_project_files(question_id)

        logging.info(
            f"Step 3: Generating the solution for question_id: {question_id} from model: {model}"
        )
        response = ""
        if model in gpt_models:
            response = get_gpt_response(
                model,
                row["sub_type"],
                row["problem_statement"],
                files,
                model_response_format,
            )
        elif model in gemini_models:
            response = get_gemini_response(
                model,
                row["sub_type"],
                row["problem_statement"],
                files,
                model_response_format,
                api_key=google_api_key,
            )
        elif model in bedrock_models:
            model_name = bedrock_models[model]
            response = get_bedrock_response(
                model_name,
                row["sub_type"],
                row["problem_statement"],
                files,
                model_response_format,
            )

        # logging.info(f"Model Response: {response}")
        row["model_response"] = response

        solution_files = (
            json_parser(response)
            if model_response_format == "json"
            else xml_parser(response)
        )

        if solution_files:
            logging.info(
                f"Step 4: Updating the project files with the solution for question_id: {question_id}"
            )
            update_project_files(question_id, solution_files)

            logging.info(
                f"Step 5: Downloading the docker image for project type: {row['sub_type']}"
            )
            image_name = download_docker_image(row["sub_type"])

            logging.info(
                f"Step 6: Running the docker container for question_id: {question_id}"
            )
            container = run_docker_container(
                image_name,
                f"{os.getcwd()}/solutions/{question_id}",
                str(question_id),
            )

            logging.info(
                f"Step 7: Running the project tests for question_id: {question_id}"
            )
            output = run_project_tests(container, row["test_command"])
            row["output"] = output

            logging.info(
                f"Step 8: Analyze Test case result for question_id: {question_id}"
            )
            total_testcases_passed = analyze_test_case_files(
                question_id,
                row["testcase_files"],
            )
            row["total_testcases_passed"] = total_testcases_passed

            row["fully_solved"] = int(total_testcases_passed == row["total_testcases"])
        else:
            logging.info(f"Solution files not found for question_id: {question_id}")
            row["output"] = "Solution files not found"
            row["total_testcases_passed"] = 0
            row["fully_solved"] = 0

    except Exception as e:
        logging.error(
            f"An error occurred while benchmarking question_id: {question_id}, Error: {e}"
        )
        row["output"] = f"{e}"
        row["total_testcases_passed"] = 0
        row["fully_solved"] = 0

    finally:
        logging.info(
            f"Cleaning up the docker container and project directory for question_id: {question_id}"
        )
        clean_up(
            str(question_id),
            f"{os.getcwd()}/solutions/{question_id}",
        )

    return row


def main():
    model = input("Enter the model name (default=gpt-4o): ") or "gpt-4o"
    question_ids = (
        input("Enter the question IDs (eg: 123, 382, 281) or 'all': ") or "all"
    )
    iterations = int(
        input("Enter the number of times to iterate the entire dataset (default=1): ")
        or 1
    )
    workers = int(
        input("Enter the number of workers (default=2): ") or 2
    )  # Select the number of workers based on the CPU cores
    model_response_format = (
        input("Enter the model response format: json or xml (default=json): ") or "json"
    )

    timestamp = str(int(time.time()))

    logging.info(f"Model: {model}, Iterations: {iterations}, Workers: {workers}")

    logging.info("Creating Output Directories")
    create_output_directories(model)

    # Load the questions
    df = pd.read_csv("project_questions.csv")
    df["model"] = model
    # Filter the questions based on the input
    if question_ids != "all":
        question_ids = [int(qid) for qid in question_ids.split(",")]
        df = df[df["id"].isin(question_ids)]
        df = df.reset_index(drop=True)
    # df = df.head(3)  # For testing purposes

    current_iteration = 0
    last_processed_qid = 0

    try:
        for i in range(1, int(iterations) + 1):
            logging.info(
                f"Starting the project questions benchmarking for Iteration@{i}"
            )
            current_iteration = i

            # Parallelize the benchmarking process for each question
            result_df = pd.DataFrame()
            with ProcessPoolExecutor(max_workers=workers) as executor:
                futures = [
                    executor.submit(
                        benchmark_question, row, model, i, model_response_format
                    )
                    for _, row in df.iterrows()
                ]

                # Collect the results as they complete
                for future in as_completed(futures):
                    result_row = future.result()
                    result_df = pd.concat(
                        [result_df, pd.DataFrame([result_row])], ignore_index=True
                    )
                    # Save the results to a CSV file as they complete
                    result_df.to_csv(
                        f"output_csv/{model}/partial_output/project_questions_output_iteration_{i}_{model_response_format}_{timestamp}.csv",
                        index=False,
                    )
                    last_processed_qid = result_row["id"]

            # Move the final output file to the output folder
            shutil.move(
                f"output_csv/{model}/partial_output/project_questions_output_iteration_{i}_{model_response_format}_{timestamp}.csv",
                f"output_csv/{model}/project_questions_output_iteration_{i}_{model_response_format}_{timestamp}.csv",
            )

    except Exception as e:
        logging.error(
            f"Error occurred during Iteration@{current_iteration}, Last qid processed: {last_processed_qid}, Error: {e}"
        )
        return


if __name__ == "__main__":
    main()
