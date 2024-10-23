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
import xml.etree.ElementTree as ET
from dotenv import load_dotenv
from concurrent.futures import ProcessPoolExecutor, as_completed


load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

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


def benchmark_question(row, model, pass_k):
    question_id = row["id"]

    print(f"Starting benchmarking for question_id: {question_id}, pass@{pass_k}")

    print(f"Step 1: Downloading the project files for question_id: {question_id}")
    download_project_files(question_id, row["project_url"])

    print(f"Step 2: Parsing the project files for question_id: {question_id}")
    files = parse_project_files(question_id)

    print(
        f"Step 3: Generating the solution for question_id: {question_id} from model: {model}"
    )
    response = get_model_response(
        model,
        row["sub_type"],
        row["problem_statement"],
        files,
    )

    solution_files = json_parser(response)

    if solution_files:
        print(
            f"Step 5: Updating the project files with the solution for question_id: {question_id}"
        )
        update_project_files(question_id, solution_files)

        print(
            f"Step 6: Downloading the docker image for project type: {row['sub_type']}"
        )
        image_name = download_docker_image(row["sub_type"])

        print(f"Step 7: Running the docker container for question_id: {question_id}")
        container = run_docker_container(
            image_name,
            f"{os.getcwd()}/solutions/{question_id}",
            str(question_id),
        )

        print(f"Step 8: Running the project tests for question_id: {question_id}")
        output = run_project_tests(container, row["test_command"])
        row["output"] = output

        print(f"Step 10: Analyze Test case result for question_id: {question_id}")
        total_testcases_passed, total_testcases = analyze_test_case_files(
            question_id,
            row["testcases"],
            row["testcase_files"],
        )
        row["total_testcases_passed"] = total_testcases_passed
        row["total_testcases"] = total_testcases

        print(
            f"Step 11: Cleaning up the docker container and project directory for question_id: {question_id}"
        )
        clean_up(
            str(question_id),
            f"{os.getcwd()}/solutions/{question_id}",
        )

    else:
        print(f"Solution files not found for question_id: {question_id}")

    print(f"Completed benchmarking for question_id: {question_id}, pass@{pass_k}")

    return row


def download_docker_image(project_type):
    """
    Download the Docker image for the given project type.

    Args:
        project_type (str): The type of the project.

    Returns:
        str: The name of the Docker image if successful, None otherwise.
    """

    if project_type not in docker_images:
        print(f"Unknown project type: {project_type}")
        return

    image_name = docker_images[project_type]

    try:
        client = docker.from_env()
        print(f"Pulling Docker image: {image_name}")
        client.images.pull(image_name)
        print(f"Successfully downloaded {image_name}")
        return image_name
    except docker.errors.APIError as e:
        print(f"Error pulling Docker image {image_name}: {e}")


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
        print(f"Running Docker container: {image_name}")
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
        print(f"Container: {container.id} started successfully")
        return container
    except docker.errors.APIError as e:
        print(f"Error running Docker container {image_name}: {e}")
        return ""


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
        print(f"Container: {container_name} removed successfully")

        # Remove the project directory
        if os.path.exists(project_path):
            shutil.rmtree(project_path)
            print(f"Project directory: {project_path} removed successfully")
    except docker.errors.NotFound:
        print(f"Container: {container_name} not found")
    except docker.errors.APIError as e:
        print(f"Error cleaning up Docker container {container_name}: {e}")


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
            print(f"Running project tests: {cmd}")
            exit_code, output = container.exec_run(f"/bin/bash -c '{cmd}'")
            print(f"Project tests output: {output.decode()}")
            test_outputs.append(output.decode())
            if exit_code != 0:
                print("Failure while running project tests")
                return output.decode()

        print("Project tests ran successfully")
        return "\n\n".join(test_outputs)
    except docker.errors.APIError as e:
        print(f"Error running project tests: {e}")
        return ""


# def find_test_case_files(question_id, file_names):
#     source_folder = f"solutions/{question_id}"
#     target_folder = f"testcases/{question_id}"
#
#     # Traverse the directory tree
#     for root, dirs, files in os.walk(source_folder):
#         for file_name in file_names:
#             if file_name in files:
#                 # Construct the full path of the found file
#                 source_file_path = os.path.join(root, file_name)
#                 target_file_path = os.path.join(target_folder, file_name)
#
#                 # Create target folder if it doesn't exist
#                 if not os.path.exists(target_folder):
#                     os.makedirs(target_folder)
#
#                 # Move the file
#                 shutil.move(source_file_path, target_file_path)
#                 print(f"File '{file_name}' has been moved to '{target_folder}'.")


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
        print(f"Error parsing XML file {file_path}: {e}")
        return 0

    for testcase in root.iter("testcase"):
        failure = testcase.find("failure")
        error = testcase.find("error")

        if failure is None and error is None:
            passed_testcases += 1

    return passed_testcases


def analyze_test_case_files(question_id, testcases, file_names):
    source_folder = f"solutions/{question_id}"
    total_testcases_passed = 0
    testcases = eval(testcases)
    total_testcases = len(testcases)
    file_names = eval(file_names)
    excluded_dirs = {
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
    }

    for root, dirs, files in os.walk(source_folder):
        dirs[:] = [d for d in dirs if d not in excluded_dirs]
        for file_name in file_names:
            if file_name in files:
                source_file_path = os.path.join(root, file_name)
                print(f"Source File Path: {source_file_path}")
                total_testcases_passed += parse_test_result(source_file_path)

    return total_testcases_passed, total_testcases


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
        try:
            return json.loads(match.group(1).strip())
        except Exception as e:
            print(f"Error in json_parser: {e}")
            return {}
    else:
        return {}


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
            # Download the file
            print(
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
                extract_dir = f"solutions/{question_id}"
                if os.path.exists(extract_dir):
                    print(
                        f"Directory already exists at {extract_dir}, deleting and recreating it."
                    )
                    shutil.rmtree(extract_dir)  # Remove existing directory

                zip_ref.extractall(extract_dir)
                print(f"Project files fetched and saved at {extract_dir}")

            # Remove the downloaded zip file after successful extraction
            os.remove(file_name)
            success = True

        except zipfile.BadZipFile as e:
            print(f"Error: {e}. The file seems corrupted. Retrying...")
            attempt += 1
            os.remove(file_name)  # Remove corrupted zip file before retrying

        except Exception as e:
            print(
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
    final_files = []
    # read the files in the directory and store {file: content} object in a list
    for root, dirs, files in os.walk(path):
        if "node_modules" not in root:
            for file_name in files:
                # print(f"File Name: {root}/{file_name}")
                file = {}
                file_name = os.path.join(root, file_name)
                with open(file_name, "r") as f:
                    if any(file_name.endswith(ext) for ext in allowed_file_extensions):
                        file[file_name] = f.read()
                        final_files.append(file)
    final_files = json.dumps(final_files).replace('"', "'")
    # print(f"Project Files: {final_files}")
    return final_files


def get_model_response(model, sub_type, problem_description, files):
    """
    Get the model response for the given problem description and project files.

    Args:
        model (str): The name of the model.
        sub_type (str): The type of the project.
        problem_description (str): The description of the problem.
        files (str): The JSON string containing project files.

    Returns:
        str: The response from the model.
    """
    prompt = f"Complete the {sub_type} project. Provide me the response in json format in a json code block: {{'<relative_path>/file_name_1': 'file_content_1', '<relative_path>/file_name_2': 'file_content_2'}} only for the required files needed to solve the problem. Do not provide any additional instructions. Provide the relative file path as a key in json object just like how it is provided in the attached files in prompt. \nProblem Statement:{problem_description}\n\nProject Files: {files}"
    # print(f"Prompt: {prompt}")
    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    payload = {"model": model, "messages": [{"role": "user", "content": f"{prompt}"}]}

    response = requests.post(url, headers=headers, data=json.dumps(payload))

    if response.status_code == 200:
        response = response.json()
        # print(f"Response: {response['choices'][0]['message']['content']}")
        return response["choices"][0]["message"]["content"]
    else:
        print(
            f"Error in model_response: Model Name: {model}, Status Code: {response.status_code}, Response: {response.text}"
        )
        return ""


def update_project_files(question_id, solution_files):
    """
    Update the project files with the solution files.

    Args:
        question_id (str): The ID of the question.
        solution_files (dict): The dictionary containing file paths and their content.
    """
    path = f"solutions/{question_id}"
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


def create_output_directories(model):
    """
    Create the output directories if they don't exist.
    """
    if not os.path.exists("output_csv"):
        os.makedirs("output_csv")

    if not os.path.exists("output_csv/pass_k_results"):
        os.makedirs("output_csv/pass_k_results")

    if not os.path.exists(f"output_csv/{model}"):
        os.makedirs(f"output_csv/{model}")

    if not os.path.exists(f"output_csv/pass_k_results/{model}"):
        os.makedirs(f"output_csv/pass_k_results/{model}")


def main():
    # get model name from the user
    model = input("Enter the model name: ")
    pass_k = input("Enter the pass@k: ")
    timestamp = str(int(time.time()))
    # num_of_questions = input("Enter the number of questions to benchmark: ")

    print("Creating the output directories")
    create_output_directories(model)

    print("Fetching all the project questions")
    df = pd.read_csv("project_questions_v3.csv")
    df["model"] = model
    # if num_of_questions:
    #     df = df.head(int(num_of_questions))

    # df = df[df["id"] == 1810885]
    # df.reset_index(drop=True, inplace=True)
    pass_k_results = pd.DataFrame()

    for i in range(1, int(pass_k) + 1):
        print(f"Starting the project questions benchmarking for pass@{i}")
        # Parallelize the benchmarking process for each question
        result_df = pd.DataFrame()
        with ProcessPoolExecutor(max_workers=6) as executor:
            futures = [
                executor.submit(benchmark_question, row, model, i)
                for _, row in df.iterrows()
            ]

            # Collect the results as they complete
            for future in as_completed(futures):
                result_row = future.result()
                result_df = pd.concat(
                    [result_df, pd.DataFrame([result_row])], ignore_index=True
                )
        result_df.to_csv(
            f"output_csv/{model}/project_questions_output_pass_{i}_{timestamp}.csv",
            index=False,
        )
        pass_k_results = pd.concat([pass_k_results, result_df], ignore_index=True)

    # Calculate the average testcases passed for each question and final pass@k score
    pass_k_results = (
        pass_k_results.groupby("id")
        .agg(
            name=("name", "first"),
            type=("type", "first"),
            problem_statement=("problem_statement", "first"),
            project_url=("project_url", "first"),
            sub_type=("sub_type", "first"),
            test_command=("test_command", "first"),
            testcases=("testcases", "first"),
            testcase_files=("testcase_files", "first"),
            avg_testcases_passed=("total_testcases_passed", "mean"),
            total_testcases=("total_testcases", "first"),
            model=("model", "first"),
        )
        .reset_index()
    )

    pass_k_results[f"pass_{pass_k}"] = (
        pass_k_results["avg_testcases_passed"] == pass_k_results["total_testcases"]
    )

    # Store the final pass@k results
    pass_k_results.to_csv(
        f"output_csv/pass_k_results/{model}/pass_k_results_{model}_{timestamp}.csv",
        index=False,
    )


if __name__ == "__main__":
    main()
