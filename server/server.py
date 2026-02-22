import json
import os
from concurrent import futures

import grpc
import todo_pb2
import todo_pb2_grpc

TASKS_FILE = "tasks.json"


def load_tasks():
    if not os.path.exists(TASKS_FILE):
        return [], 1
    with open(TASKS_FILE, "r") as f:
        data = json.load(f)
    tasks = [todo_pb2.Task(**t) for t in data.get("tasks", [])]
    counter = data.get("counter", 1)
    return tasks, counter


def save_tasks(tasks, counter):
    data = {
        "counter": counter,
        "tasks": [
            {"id": t.id, "title": t.title, "completed": t.completed} for t in tasks
        ],
    }
    with open(TASKS_FILE, "w") as f:
        json.dump(data, f, indent=2)


class TodoService(todo_pb2_grpc.TodoServiceServicer):
    def __init__(self):
        self.tasks, self.counter = load_tasks()

    def AddTask(self, request, context):
        task = todo_pb2.Task(id=self.counter, title=request.title, completed=False)
        self.tasks.append(task)
        self.counter += 1
        save_tasks(self.tasks, self.counter)

        return todo_pb2.TaskResponse(message="Task added successfully", task=task)

    def ListTasks(self, request, context):
        return todo_pb2.TaskList(tasks=self.tasks)

    def CompleteTask(self, request, context):
        for task in self.tasks:
            if task.id == request.id:
                task.completed = True
                save_tasks(self.tasks, self.counter)
                return todo_pb2.TaskResponse(
                    message="Task marked as completed", task=task
                )

        return todo_pb2.TaskResponse(message="Task not found")


def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    todo_pb2_grpc.add_TodoServiceServicer_to_server(TodoService(), server)
    server.add_insecure_port("[::]:50051")
    server.start()
    print("Server started on port 50051")
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
