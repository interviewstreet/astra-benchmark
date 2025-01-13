import os
import logging
import pandas as pd
import numpy as np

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

    dataframes = []

    for file in csv_files:
        logging.info(f"Reading file: {file}")
        file_path = os.path.join(folder_path, file)
        dataframes.append(pd.read_csv(file_path))

    logging.info("Concatenating all the dataframes")
    pass_k_results_df = pd.concat(dataframes, ignore_index=True)
    pass_k_results_df = pass_k_results_df[
        ~pass_k_results_df["output"].fillna("").str.contains("Error in xml")
    ]
    pass_k_results_df = pass_k_results_df[
        ~pass_k_results_df["output"].fillna("").str.contains("Error in json")
    ]
    pass_k_results_df = pass_k_results_df[
        ~pass_k_results_df["output"].fillna("").str.contains("Failed to download")
    ]

    result_counts = pass_k_results_df.groupby("id").size()

    if (result_counts < pass_k).any():
        failed_results = result_counts[result_counts < pass_k]
        raise ValueError(
            f"The following questions have less than {pass_k} results, please re-run the pipeline for these questions again: {failed_results}"
        )

    # select only the first pass_k results for each question
    pass_k_results_df = pass_k_results_df.groupby("id").head(pass_k)

    # calculate individual scores
    pass_k_results_df["score"] = (
        pass_k_results_df["total_testcases_passed"]
        / pass_k_results_df["total_testcases"]
    )

    # calculate average score
    pass_k_results_df["average_testcases_passed"] = pass_k_results_df.groupby("id")[
        "total_testcases_passed"
    ].transform("mean")

    # calculate average score
    pass_k_results_df["average_score"] = pass_k_results_df.groupby("id")[
        "score"
    ].transform("mean")

    # calculate standard deviation
    pass_k_results_df["standard_deviation"] = (
        pass_k_results_df["score"] - pass_k_results_df["average_score"]
    ) ** 2
    pass_k_results_df["standard_deviation"] = (
        pass_k_results_df.groupby("id")["standard_deviation"].transform("sum") / pass_k
    )
    pass_k_results_df["standard_deviation"] = np.sqrt(
        pass_k_results_df["standard_deviation"]
    )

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
            avg_testcases_passed=("average_testcases_passed", "first"),
            avg_score=("average_score", "first"),
            avg_std_deviation=("standard_deviation", "mean"),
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
