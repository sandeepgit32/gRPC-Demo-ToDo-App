import grpc
import todo_pb2
import todo_pb2_grpc


def run():
    channel = grpc.insecure_channel("localhost:50051")
    stub = todo_pb2_grpc.TodoServiceStub(channel)

    while True:
        print("\n1. Add Task")
        print("2. List Tasks")
        print("3. Complete Task")
        print("4. Exit")

        choice = input("Choose option: ")

        if choice == "1":
            title = input("Enter task title: ")
            response = stub.AddTask(todo_pb2.AddTaskRequest(title=title))
            print(response.message)

        elif choice == "2":
            response = stub.ListTasks(todo_pb2.Empty())
            for task in response.tasks:
                status = "✔" if task.completed else "✗"
                print(f"{task.id}. {task.title} [{status}]")

        elif choice == "3":
            task_id = int(input("Enter task ID: "))
            response = stub.CompleteTask(todo_pb2.TaskId(id=task_id))
            print(response.message)

        elif choice == "4":
            break


if __name__ == "__main__":
    run()
