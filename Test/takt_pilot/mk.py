import json,datetime
t=datetime.datetime.utcnow().isoformat()+"Z"
rec={"name":"taskB","status":"pending","content":"Create wordcount.py with count_words(text)->dict of lowercase word frequencies (split on non-letters) and test_wordcount.py (pytest).","worktree":True,"workflow":"pilot-flow","created_at":t,"started_at":None,"completed_at":None}
json.dump({"version":1,"tasks":[rec]},open(".takt/tasks.yaml","w"),indent=2)
