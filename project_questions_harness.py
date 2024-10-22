import json
import re
import requests
import zipfile
import pandas as pd
import os
import docker
import shutil
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

docker_images = {
    "angularjs": "node:14",
    "angularjs_vm": "node:14",
    "dotnet6_0": "mcr.microsoft.com/dotnet/aspnet:6.0",
    "java17_0__maven": "maven:3.8.7-openjdk-18",
    "java_spring_boot": "openjdk:17-jdk-slim",
    "jupyter": "jupyter/base-notebook",
    "nodejs18_15": "node:18.15",
    "nodejs18_15__reactjs": "node:18.15",
    "python3_11__django": "python:3.11",
    "reactjs": "node:16",
    "reactjs14_vm": "node:14",
    "reactjs_vm": "node:16",
    "ruby3_2__rails": "ruby:3.2",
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
        # Run the project tests in the docker container
        print(f"Running project tests: {test_command}")
        exit_code, output = container.exec_run(test_command)
        print(f"Project tests output: {output.decode()}")
        if exit_code == 0:
            print("Project tests ran successfully")
            return output.decode()
        else:
            print("Failure while running project tests")
            return output.decode()
    except docker.errors.APIError as e:
        print(f"Error running project tests: {e}")
        return ""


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


def download_project_files(question_id, project_url):
    """
    Download and extract project files from a URL.

    Args:
        question_id (str): The ID of the question.
        project_url (str): The URL to download the project files from.
    """
    url = project_url
    file_name = url.split("/")[-1]
    response = requests.get(url)
    with open(file_name, "wb") as file:
        file.write(response.content)
        # unzip the file in a directory, delete the directory if it exists
        with zipfile.ZipFile(file_name, "r") as zip_ref:
            if not os.path.exists(f"solutions/{question_id}"):
                zip_ref.extractall(f"solutions/{question_id}")
                print(f"Project files fetched and saved at /solutions/{question_id}")
            else:
                print(f"Directory already exists at /solutions/{question_id}")
        # Remove the zip file
        os.remove(file_name)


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
    prompt = f"Complete the {sub_type} project. Provide me the response in json format: {{'<relative_path>/file_name_1': 'file_content_1', '<relative_path>/file_name_2': 'file_content_2'}} only for the required files needed to solve the problem. Do not provide any additional instructions. Provide the relative file path as a key in json object just like how it is provided in the attached files in prompt. \nProblem Statement:{problem_description}\n\nProject Files: {files}"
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
        with open(file_path, "w") as f:
            f.write(file_content)


def main():
    # get model name from the user
    model = input("Enter the model name: ")
    pass_k = input("Enter the pass@k: ")
    num_of_questions = input("Enter the number of questions to benchmark: ")

    print("Fetching all the project questions")
    df = pd.read_csv("project_questions.csv")
    if num_of_questions:
        df = df.head(int(num_of_questions))

    for i in range(1, int(pass_k) + 1):
        print(f"Starting the project questions benchmarking for pass@{i}")

        for index, row in df.iterrows():
            print("---------------------------------------------------")
            print(
                f"Step 1: Downloading the project files for question_id: {df['id'].values[index]}"
            )
            download_project_files(
                df["id"].values[index], df["project_url"].values[index]
            )

            print(
                f"Step 2: Parsing the project files for question_id: {df['id'].values[index]}"
            )
            files = parse_project_files(df["id"].values[index])

            print(
                f"Step 3: Generating the solution for question_id: {df['id'].values[index]} from model: {model}"
            )
            response = get_model_response(
                model,
                df["sub_type"].values[index],
                df["problem_statement"].values[index],
                files,
            )

            print(
                f"Step 4: Parsing the solution files for question_id: {df['id'].values[index]}"
            )
            solution_files = json_parser(response)

            if solution_files:
                print(
                    f"Step 5: Updating the project files with the solution for question_id: {df['id'].values[index]}"
                )
                update_project_files(df["id"].values[index], solution_files)

                print(
                    f"Step 6: Downloading the docker image for project type: {df['sub_type'].values[index]}"
                )
                image_name = download_docker_image(df["sub_type"].values[index])

                print(
                    f"Step 7: Running the docker container for question_id: {df['id'].values[index]}"
                )
                container = run_docker_container(
                    image_name,
                    f"{os.getcwd()}/solutions/{df['id'].values[index]}",
                    str(df["id"].values[index]),
                )

                print(
                    f"Step 8: Running the project tests for question_id: {df['id'].values[index]}"
                )
                # Run the project tests in the docker container
                output = run_project_tests(container, df["test_command"].values[index])
                df.loc[index, "output"] = output

                print(
                    f"Step 9: Cleaning up the docker container and project directory for question_id: {df['id'].values[index]}"
                )
                clean_up(
                    str(df["id"].values[index]),
                    f"{os.getcwd()}/solutions/{df['id'].values[index]}",
                )

            else:
                print(
                    f"Solution files not found for question_id: {df['id'].values[index]}"
                )

            print("---------------------------------------------------")
        df.to_csv("project_questions_output.csv", index=False)
        print("Completed the project questions benchmarking")


if __name__ == "__main__":
    main()
