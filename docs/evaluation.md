# Retrieval Evaluation

## 1. Overview

The evaluation module measures the quality of the document retrieval pipeline in Cognexa AI.

It evaluates whether the retrieval system returns relevant document chunks for a given query and whether those chunks appear in useful ranking positions.

The evaluation uses the production `RetrievalService` rather than a separate mock retrieval implementation.

## 2. Evaluation Scope

The current implementation evaluates the initial retrieval results before reranking and context construction.

It measures four retrieval metrics:

- Recall@K
- Precision@K
- Mean Reciprocal Rank (MRR@K)
- Normalized Discounted Cumulative Gain (nDCG@K)

The evaluation runner does not invoke the LLM. It focuses specifically on retrieval quality.

## 3. Benchmark Dataset

The initial benchmark uses the fictional **Cognexa AI Employee Handbook**.

| Attribute | Value |
|---|---|
| Dataset | Cognexa AI Employee Handbook Retrieval Benchmark |
| Document chunks | 13 |
| Evaluation questions | 8 |
| Relevance judgments | 104 |
| Relevant judgments | 22 |
| Irrelevant judgments | 82 |
| Evaluation cutoff (K) | 10 |

The dataset is stored at:

`data/evaluation/handbook_retrieval.json`

Each evaluation case contains a question and relevance grades for the document chunks.

### Relevance Grading

| Grade | Meaning |
|---|---|
| 0 | Irrelevant |
| 1 | Partially relevant |
| 2 | Substantially relevant |
| 3 | Directly answers the question |

## 4. Evaluation Metrics

The evaluation module calculates four standard information-retrieval metrics.

### 4.1 Recall@K

Measures how many of the relevant chunks were retrieved within the top K results.

\[
Recall@K = \frac{\text{Relevant chunks retrieved in top K}}{\text{Total relevant chunks}}
\]

A higher recall indicates that the retrieval system misses fewer relevant chunks.

### 4.2 Precision@K

Measures the proportion of relevant chunks among the top K retrieved results.

\[
Precision@K = \frac{\text{Relevant chunks retrieved in top K}}{K}
\]

The denominator is always K, even when fewer than K results are returned.

### 4.3 Mean Reciprocal Rank (MRR@K)

Measures how early the first relevant result appears in the retrieved ranking.

\[
MRR@K = \frac{1}{\text{Rank of the first relevant result}}
\]

If no relevant result appears within the top K, the reciprocal rank is zero.

### 4.4 Normalized Discounted Cumulative Gain (nDCG@K)

Measures ranking quality while considering different levels of relevance.

The implementation uses graded relevance and exponential gain:

\[
DCG@K = \sum_{i=1}^{K}\frac{2^{rel_i}-1}{\log_2(i+1)}
\]

\[
nDCG@K = \frac{DCG@K}{IDCG@K}
\]

Where:

- `rel_i` is the relevance grade of the result at position i.
- `DCG@K` measures the quality of the actual ranking.
- `IDCG@K` is the ideal DCG obtained by sorting results by relevance.

A higher nDCG indicates that highly relevant chunks appear closer to the top of the ranking.

### Implementation Notes

- Recall, Precision, and MRR use binary relevance: a relevance grade greater than zero is considered relevant.
- nDCG uses the original graded relevance values.
- The evaluation supports macro-averaging across multiple queries.

## 5. Benchmark Results

The initial benchmark was executed against the production retrieval service using the handbook evaluation dataset.

### Aggregate Results

| Metric | Result |
|---|---:|
| Mean Recall@10 | 1.0000 |
| Mean Precision@10 | 0.2750 |
| Mean MRR@10 | 0.9375 |
| Mean nDCG@10 | 0.8900 |
| Total Queries | 8 |

### Per-Query Results

| Query | Recall@10 | Precision@10 | MRR@10 | nDCG@10 |
|---|---:|---:|---:|---:|
| Remote-working days | 1.0000 | 0.2000 | 1.0000 | 1.0000 |
| Annual leave days | 1.0000 | 0.3000 | 1.0000 | 0.9675 |
| Sick leave documentation | 1.0000 | 0.3000 | 1.0000 | 0.7075 |
| Leave request approval | 1.0000 | 0.3000 | 1.0000 | 0.9173 |
| Learning allowance | 1.0000 | 0.3000 | 1.0000 | 0.9942 |
| Security incident response | 1.0000 | 0.3000 | 0.5000 | 0.6398 |
| Restricted public AI data | 1.0000 | 0.4000 | 1.0000 | 0.8935 |
| Exit asset return | 1.0000 | 0.1000 | 1.0000 | 1.0000 |

### Initial Observations

- Recall@10 of 1.0 indicates that all benchmark-relevant chunks were retrieved within the top 10 results.
- Mean Precision@10 of 0.2750 indicates that 27.5% of the top 10 retrieved positions were relevant on average.
- Mean MRR@10 of 0.9375 indicates that the first relevant result generally appeared near the top.
- Mean nDCG@10 of 0.8900 indicates strong overall ranking quality, although some queries need ranking improvements.

These results establish an initial retrieval baseline. They should not be interpreted as proof of production-scale performance.

## 6. Running the Evaluation

Run the evaluation from the project root directory.

### Prerequisites

- Python dependencies installed using `uv`.
- Required environment variables configured.
- Neon PostgreSQL accessible.
- Pinecone accessible.
- The handbook document indexed and accessible to the evaluation user.

### Configure the Evaluation User

Set the ID of an existing user who has access to the indexed handbook document:

`$env:EVALUATION_USER_ID = "<evaluation-user-uuid>"`

### Execute the Benchmark

Run the following command:

`uv run python -m scripts.evaluate_handbook_retrieval`

The script loads the evaluation dataset, executes retrieval through the production `RetrievalService`, and calculates metrics at K=10.

### Evaluation Output

The script displays individual query metrics and the aggregate evaluation summary in the terminal.

It also exports the complete evaluation report to:

`data/evaluation/results/handbook_retrieval_latest.json`

The JSON report contains:

- Evaluation timestamp in UTC.
- Dataset name and evaluation cutoff.
- Individual questions.
- Retrieved chunk IDs for each question.
- Per-query retrieval metrics.
- Aggregate evaluation metrics.

The latest report is overwritten when the benchmark is executed again.

## 7. Limitations

The current evaluation provides an initial retrieval-quality baseline. It has several limitations:

- **Small dataset:** The benchmark contains only 8 questions and 13 document chunks.
- **Limited document coverage:** Evaluation currently uses one fictional employee handbook.
- **Manual relevance judgments:** Relevance grades are assigned manually and may contain subjective judgments.
- **Fixed retrieval cutoff:** The current benchmark evaluates results at K=10.
- **Retrieval-only evaluation:** The runner evaluates initial retrieval results before reranking and context construction.
- **No generation evaluation:** LLM answer correctness, faithfulness, citation accuracy, and hallucination rates are not evaluated.
- **Limited scalability evidence:** These results do not demonstrate performance on large document collections or production workloads.

## 8. Future Improvements

The evaluation framework can be extended with the following improvements:

1. Expand the benchmark with more questions, documents, and edge cases.
2. Add datasets covering different document types and business domains.
3. Evaluate retrieval performance at multiple K values.
4. Compare retrieval results before and after reranking.
5. Introduce automated evaluation of generated answers.
6. Measure answer faithfulness and citation correctness.
7. Track retrieval latency and resource consumption.
8. Establish benchmark thresholds and regression tests for future retrieval changes.

## 9. Conclusion

The evaluation module provides a reproducible baseline for measuring retrieval quality in Cognexa AI.

It uses the production retrieval service, graded relevance judgments, standard information-retrieval metrics, and JSON report export.

The current benchmark establishes a foundation for measuring and improving retrieval performance as the application evolves.
