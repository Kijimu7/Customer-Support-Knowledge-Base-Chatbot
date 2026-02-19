from indexers.csv_indexer import index_csv_file

index_csv_file('data/csv/single_qna.csv')
index_csv_file('data/csv/multi_questions.csv')
index_csv_file('data/csv/multi_answers.csv')
print('Done indexing!')
