import os
import logging
import pandas as pd

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s"
)


def create_output_directories(model):
    """
    Create the output directories if they don't exist.
    """
    if not os.path.exists("pass_k_result"):
        os.makedirs("pass_k_result")

    if not os.path.exists(f"pass_k_result/{model}"):
        os.makedirs(f"pass_k_result/{model}")


def calc_pass_k(series, k):
    """
    series.sum() represents the total number of successful (correct) outputs across all samples.
    k represents the total number of samples.
    """
    return 1 - (1 - series.sum() / k) ** k


def calc_pass_1(series, k):
    """
    count of perfect solution/ count of k

    series.sum() represents the total number of successful (correct) outputs across all samples.
    k represents the total number of samples.
    """
    return series.sum() / k


def main():
    model = input("Enter the model name for which pass_k value needs to calculated: ")
    pass_k = int(input("Enter the pass k value: "))

    folder_path = f"output_csv/{model}"

    logging.info(f"Creating output directory if not exists: pass_k_result/{model}")
    create_output_directories(model)

    csv_files = [file for file in os.listdir(folder_path) if file.endswith(".csv")]
    if len(csv_files) < pass_k:
        logging.error(
            f"Value of pass_k should be less than or equal to the number of output files in the folder {folder_path}"
        )
        return
    else:
        csv_files = csv_files[:pass_k]
    dataframes = []

    for file in csv_files:
        logging.info(f"Reading file: {file}")
        file_path = os.path.join(folder_path, file)
        dataframes.append(pd.read_csv(file_path))

    logging.info("Concatenating all the dataframes")
    pass_k_results_df = pd.concat(dataframes, ignore_index=True)

    logging.info("Calculating the pass k results")

    pass_k_results_df = (
        pass_k_results_df.groupby("id")
        .agg(
            name=("name", "first"),
            type=("type", "first"),
            problem_statement=("problem_statement", "first"),
            project_url=("project_url", "first"),
            sub_type=("sub_type", "first"),
            model=("model", "first"),
            test_command=("test_command", "first"),
            testcases=("testcases", "first"),
            testcase_files=("testcase_files", "first"),
            total_testcases=("total_testcases", "first"),
            avg_testcases_passed=("total_testcases_passed", "mean"),
            pass_k=("fully_solved", lambda x: calc_pass_k(x, pass_k)),
            pass_1_k=("fully_solved", lambda x: calc_pass_1(x, pass_k)),
        )
        .reset_index()
    )

    pass_k_results_df.rename(
        columns={"pass_k": f"pass@{pass_k}", "pass_1_k": f"pass@1_k={pass_k}"},
        inplace=True,
    )

    logging.info("Writing the pass k results to a csv file")
    pass_k_results_df.to_csv(
        f"pass_k_result/{model}/pass_k_results_{model}_pass_{pass_k}.csv", index=False
    )


if __name__ == "__main__":
    main()
