# Understanding gRPC: A Deep Dive Through a Python Todo Application

## Table of Contents

1. [What is gRPC?](#1-what-is-grpc)
2. [Core Concepts](#2-core-concepts)
3. [Protocol Buffers — The Contract](#3-protocol-buffers--the-contract)
4. [The Generated Code — What the Compiler Produces](#4-the-generated-code--what-the-compiler-produces)
5. [The Server](#5-the-server)
6. [The Client](#6-the-client)
7. [Request Lifecycle — End to End](#7-request-lifecycle--end-to-end)
8. [Data Persistence Layer](#8-data-persistence-layer)
9. [Running the Application](#9-running-the-application)
10. [Summary and Key Takeaways](#10-summary-and-key-takeaways)

---

## 1. What is gRPC?

**gRPC** (Google Remote Procedure Call) is a high-performance, open-source framework that allows programs to call functions on a remote machine as if they were local functions. It was developed by Google and released in 2015, and is now a Cloud Native Computing Foundation (CNCF) project used widely in microservices, distributed systems, and APIs.

### gRPC vs REST — Why Should You Care?

Most students are familiar with REST APIs, where a client sends an HTTP request with a verb (`GET`, `POST`, etc.) to a URL, and receives a JSON response. gRPC is fundamentally different in several important ways:

| Feature | REST (JSON over HTTP/1.1) | gRPC (Protobuf over HTTP/2) |
|---|---|---|
| Protocol | HTTP/1.1 | HTTP/2 |
| Data format | JSON (text) | Protocol Buffers (binary) |
| API contract | Informal (OpenAPI optional) | Mandatory `.proto` file |
| Code generation | Manual or via tools | Built-in |
| Streaming | Limited | Native bidirectional |
| Performance | Moderate | High |
| Type safety | Weak | Strong |

The binary encoding of Protobuf makes gRPC payloads significantly smaller and faster to serialise/deserialise than JSON. This matters at scale, where microservices may exchange millions of messages per second.

### The Four Types of gRPC Communication

gRPC supports four communication patterns. This demo uses the simplest one, but you should know all four:

1. **Unary RPC** — one request, one response. This is what we use.  
   `client → request → server → response → client`

2. **Server-side streaming RPC** — the client sends one request, and the server streams back a sequence of responses.

3. **Client-side streaming RPC** — the client streams a sequence of requests, and the server replies with a single response.

4. **Bidirectional streaming RPC** — both sides stream messages to each other simultaneously.

---

## 2. Core Concepts

Before reading any code, you need to understand these four pillars of gRPC:

### 2.1 Protocol Buffers (Protobuf)

Protocol Buffers is Google's language-neutral, platform-neutral, extensible mechanism for serialising structured data. You define the structure of your data once in a `.proto` file. The `protoc` compiler then generates source code in any supported language (Python, Go, Java, C++, etc.) that can read and write that structured data.

Think of a `.proto` file as a strongly typed contract that both the server and client must honour.

### 2.2 The Service Definition

Inside the `.proto` file you define not only your data structures (called **messages**) but also the **service** — a named collection of **RPC methods** that the server will expose. Each RPC method has a clearly defined input message type and output message type.

### 2.3 Stubs

A **stub** is auto-generated client-side code that makes calling a remote server method look like calling a local function. The stub handles all the networking: opening the connection, serialising the request into binary, sending it over HTTP/2, receiving the binary response, and deserialising it back into a Python object. You never write this code yourself.

### 2.4 Channels

A **channel** is the underlying HTTP/2 connection between a client and a server. It manages connection pooling, reconnection logic, and transport-level details transparently.

---

## 3. Protocol Buffers — The Contract

The `.proto` file is the single most important file in a gRPC project. Everything else is derived from it.

```proto
syntax = "proto3";              // line 1 — use Protocol Buffers version 3

package todo;                   // line 3 — namespace to avoid name collisions

service TodoService {           // line 6 — declares the remotely callable service
  rpc AddTask (AddTaskRequest) returns (TaskResponse);   // line 8
  rpc ListTasks (Empty) returns (TaskList);              // line 10
  rpc CompleteTask (TaskId) returns (TaskResponse);      // line 12
}

message Empty {}                // line 15 — an empty message (used where no input is needed)

message Task {                  // line 17
  int32 id = 1;                 // field number 1
  string title = 2;             // field number 2
  bool completed = 3;           // field number 3
}

message AddTaskRequest {        // line 23
  string title = 1;
}

message TaskId {                // line 27
  int32 id = 1;
}

message TaskResponse {          // line 31
  string message = 1;
  Task task = 2;                // messages can be nested
}

message TaskList {              // line 36
  repeated Task tasks = 1;      // 'repeated' means a list/array
}
```

### Breaking It Down

**`syntax = "proto3"`**  
Tells the compiler which version of the Protocol Buffer language to use. `proto3` simplified the language by removing required/optional distinctions and defaulting all fields to their zero value when absent.

**`package todo`**  
Works like a namespace. The generated RPC paths will be prefixed with this package name, e.g., `/todo.TodoService/AddTask`. This prevents naming collisions when multiple `.proto` files are compiled together.

**`service TodoService { ... }`**  
This block declares the gRPC service. Each line inside is an RPC method declaration with the form:
```
rpc MethodName (InputMessage) returns (OutputMessage);
```
There are three methods defined:
- `AddTask` — takes an `AddTaskRequest` (which just contains a title string), returns a `TaskResponse`.
- `ListTasks` — takes an `Empty` message (no input needed), returns a `TaskList`.
- `CompleteTask` — takes a `TaskId` (just an integer ID), returns a `TaskResponse`.

**Field Numbers (`= 1`, `= 2`, ...)**  
Each field in a message has a unique number. This number is used in the binary encoding to identify the field — not the name. This is why Protobuf is so compact. It also means you can safely rename a field without breaking backwards compatibility, as long as the number stays the same.

**`repeated`**  
The keyword `repeated` before a field type means the field is a list. `repeated Task tasks = 1` means `tasks` is a list of `Task` objects — equivalent to `List<Task>` in Java or `list[Task]` in Python.

**Nested Messages**  
`TaskResponse` contains a `Task` field. Protobuf supports full nesting of message types; they are serialised and deserialised automatically.

### Compiling the Proto File

The `setup.sh` script runs a command like this:

```bash
python -m grpc_tools.protoc \
    -I. \
    --python_out=. \
    --grpc_python_out=. \
    todo.proto
```

This produces two files:
- `todo_pb2.py` — contains Python classes for every `message` defined in the proto file.
- `todo_pb2_grpc.py` — contains the `Stub` class (for clients) and the `Servicer` base class (for servers).

---

## 4. The Generated Code — What the Compiler Produces

You never edit the generated files. They are produced by the compiler and should be treated as read-only infrastructure. But understanding what they contain is crucial.

### 4.1 `todo_pb2_grpc.py` — The Stub (Client Side)

```python
class TodoServiceStub(object):
    def __init__(self, channel):
        self.AddTask = channel.unary_unary(
            '/todo.TodoService/AddTask',
            request_serializer=todo__pb2.AddTaskRequest.SerializeToString,
            response_deserializer=todo__pb2.TaskResponse.FromString,
            _registered_method=True)

        self.ListTasks = channel.unary_unary(
            '/todo.TodoService/ListTasks',
            request_serializer=todo__pb2.Empty.SerializeToString,
            response_deserializer=todo__pb2.TaskList.FromString,
            _registered_method=True)

        self.CompleteTask = channel.unary_unary(
            '/todo.TodoService/CompleteTask',
            request_serializer=todo__pb2.TaskId.SerializeToString,
            response_deserializer=todo__pb2.TaskResponse.FromString,
            _registered_method=True)
```

`TodoServiceStub` is what the client uses to make remote calls. In its `__init__`, each RPC method is registered on the channel using `channel.unary_unary(...)` (for unary RPCs — one request, one response).

Each call to `channel.unary_unary` binds:
- The **RPC path** — a string like `/todo.TodoService/AddTask`. This is how the server routes the incoming request to the correct handler.
- A **`request_serializer`** — a function that converts the Python request object into a binary blob (`SerializeToString`).
- A **`response_deserializer`** — a function that converts the binary blob received from the server back into a Python object (`FromString`).

When the client later calls `stub.AddTask(request)`, it is calling one of these bound channel methods — which handles all the network communication invisibly.

### 4.2 `todo_pb2_grpc.py` — The Servicer Base Class (Server Side)

```python
class TodoServiceServicer(object):
    def AddTask(self, request, context):
        context.set_code(grpc.StatusCode.UNIMPLEMENTED)
        context.set_details('Method not implemented!')
        raise NotImplementedError('Method not implemented!')

    def ListTasks(self, request, context):
        ...

    def CompleteTask(self, request, context):
        ...
```

`TodoServiceServicer` is an abstract base class. The server must subclass this and override every method. If any method is not overridden, calling it returns a gRPC `UNIMPLEMENTED` status code to the client — a safe and informative default.

Notice the two parameters every method receives:
- `request` — the deserialised Python object sent by the client (e.g., an `AddTaskRequest` instance).
- `context` — a server-side object giving access to metadata, deadlines, cancellation, and the ability to set error codes.

---

## 5. The Server

```python
import json
import os
from concurrent import futures

import grpc
import todo_pb2
import todo_pb2_grpc
```

The server imports `grpc` (the gRPC runtime library), `todo_pb2` (message classes), and `todo_pb2_grpc` (the generated servicer base class and the registration function).

### 5.1 Persistence Helpers

```python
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
```

`load_tasks()` reads `tasks.json` on startup and reconstructs `todo_pb2.Task` objects from the stored dictionaries using Python's `**` unpacking syntax. If the file does not exist yet, it returns an empty list and a starting counter of 1.

`save_tasks()` serialises each `Task` protobuf object back to a plain Python dictionary (Protobuf objects are not directly JSON-serialisable) and writes the whole structure to disk. This is called after every write operation so the state survives a server restart.

### 5.2 The Service Implementation

```python
class TodoService(todo_pb2_grpc.TodoServiceServicer):
    def __init__(self):
        self.tasks, self.counter = load_tasks()
```

`TodoService` inherits from the generated `TodoServiceServicer`. This inheritance is the contract that tells gRPC "this class provides the implementation for the `TodoService` RPC methods."

`__init__` calls `load_tasks()` so the in-memory state is always restored from disk when the server starts.

#### `AddTask`

```python
    def AddTask(self, request, context):
        task = todo_pb2.Task(id=self.counter, title=request.title, completed=False)
        self.tasks.append(task)
        self.counter += 1
        save_tasks(self.tasks, self.counter)
        return todo_pb2.TaskResponse(message="Task added successfully", task=task)
```

- `request` is an `AddTaskRequest` object. Since the client called `stub.AddTask(todo_pb2.AddTaskRequest(title=title))`, the `request.title` attribute holds the string the user typed.
- A new `todo_pb2.Task` is created using the message class from `todo_pb2`. Fields are passed as keyword arguments.
- The method returns a `todo_pb2.TaskResponse` object. gRPC serialises this return value and sends it back to the client automatically — the return statement IS the response.

#### `ListTasks`

```python
    def ListTasks(self, request, context):
        return todo_pb2.TaskList(tasks=self.tasks)
```

The simplest method. `request` is an `Empty` object (it carries no data). The method returns a `TaskList` wrapping all current tasks. gRPC handles the serialisation and transmission.

#### `CompleteTask`

```python
    def CompleteTask(self, request, context):
        for task in self.tasks:
            if task.id == request.id:
                task.completed = True
                save_tasks(self.tasks, self.counter)
                return todo_pb2.TaskResponse(
                    message="Task marked as completed", task=task
                )
        return todo_pb2.TaskResponse(message="Task not found")
```

- `request` is a `TaskId` object with an `id` field.
- The task list is scanned to find a matching ID. Protobuf message fields are accessed like regular Python attributes.
- The updated task is persisted to disk before returning.
- If no matching task is found, a `TaskResponse` with only a message (and no task) is returned. The `task` field will be absent (its zero value in proto3), which the client handles gracefully.

### 5.3 Starting the Server

```python
def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    todo_pb2_grpc.add_TodoServiceServicer_to_server(TodoService(), server)
    server.add_insecure_port("[::]:50051")
    server.start()
    print("Server started on port 50051")
    server.wait_for_termination()
```

This is the most gRPC-dense section of the code:

**`grpc.server(futures.ThreadPoolExecutor(max_workers=10))`**  
Creates a gRPC server backed by a thread pool. The `max_workers=10` means up to 10 RPC calls can be handled simultaneously, each in its own thread. This is the standard way to handle concurrent requests in Python gRPC.

**`todo_pb2_grpc.add_TodoServiceServicer_to_server(TodoService(), server)`**  
This is the auto-generated registration function. It binds the `TodoService` implementation to the server, registering all its methods so the server knows which Python function to call when an RPC arrives for each route (e.g., `/todo.TodoService/AddTask`). You must call this for every service you want to expose.

**`server.add_insecure_port("[::]:50051")`**  
Tells the server to listen on TCP port `50051` on all network interfaces (IPv4 and IPv6, thanks to `[::]`). The `insecure` part means no TLS encryption — suitable for development and local use only. In production, you would use `add_secure_port` with TLS credentials.

**`server.start()`**  
Starts the server in a background thread. The call is non-blocking.

**`server.wait_for_termination()`**  
Blocks the main thread indefinitely, keeping the process alive until the server is shut down (e.g., via Ctrl+C).

---

## 6. The Client

```python
import grpc
import todo_pb2
import todo_pb2_grpc

def run():
    channel = grpc.insecure_channel("localhost:50051")
    stub = todo_pb2_grpc.TodoServiceStub(channel)
```

**`grpc.insecure_channel("localhost:50051")`**  
Creates a channel — a logical connection to the server at `localhost:50051`. The channel is lazy: it does not immediately establish a TCP connection. The first RPC call triggers the actual connection. `insecure` means no TLS, matching the server's `add_insecure_port`.

**`todo_pb2_grpc.TodoServiceStub(channel)`**  
Creates the stub by passing the channel to it. The stub binds each RPC method to the channel internally (as we saw in Section 4.1). After this line, `stub.AddTask`, `stub.ListTasks`, and `stub.CompleteTask` are all ready to call.

### 6.1 Making RPC Calls

```python
        if choice == "1":
            title = input("Enter task title: ")
            response = stub.AddTask(todo_pb2.AddTaskRequest(title=title))
            print(response.message)
```

Calling `stub.AddTask(...)` looks like a local function call, but here is what actually happens under the hood:
1. `todo_pb2.AddTaskRequest(title=title)` creates a Protobuf message object.
2. The stub serialises it to a compact binary format using `SerializeToString`.
3. An HTTP/2 POST request is sent to the server at the path `/todo.TodoService/AddTask`, with the binary data as the body.
4. The server deserialises the binary data back to an `AddTaskRequest` Python object and calls `TodoService.AddTask`.
5. The server's return value (`TaskResponse`) is serialised to binary.
6. The binary response travels back over HTTP/2.
7. The stub deserialises it using `TaskResponse.FromString` and returns a `TaskResponse` Python object.
8. `response.message` reads the `message` field from that object.

All of steps 2–7 happen transparently inside the stub call. From the programmer's perspective, it looks like a normal function call that returns a `TaskResponse`.

```python
        elif choice == "2":
            response = stub.ListTasks(todo_pb2.Empty())
            for task in response.tasks:
                status = "✔" if task.completed else "✗"
                print(f"{task.id}. {task.title} [{status}]")
```

`todo_pb2.Empty()` creates an empty message — required because every gRPC call must have an input message. `response.tasks` is a Python list of `Task` objects automatically deserialised from the binary `TaskList` response. Each `Task`'s fields (`id`, `title`, `completed`) are accessible as normal Python attributes.

```python
        elif choice == "3":
            task_id = int(input("Enter task ID: "))
            response = stub.CompleteTask(todo_pb2.TaskId(id=task_id))
            print(response.message)
```

`todo_pb2.TaskId(id=task_id)` wraps the integer in the required `TaskId` message type. The response's `message` field confirms success or reports that the task was not found.

---

## 7. Request Lifecycle — End to End

The diagram below shows the full journey of a single `AddTask` call:

```
CLIENT                                      SERVER
──────                                      ──────
user types "Buy milk"
         │
         ▼
todo_pb2.AddTaskRequest(title="Buy milk")
         │ (Protobuf serialisation → binary bytes)
         │
         ▼
HTTP/2 POST /todo.TodoService/AddTask ──────────────────────────►
                                                                 │
                                     (Protobuf deserialisation)  │
                                      AddTaskRequest(title="Buy milk")
                                                                 │
                                              TodoService.AddTask(request, context)
                                                                 │
                                              creates Task(id=1, title="Buy milk", ...)
                                              saves to tasks.json
                                              returns TaskResponse(...)
                                                                 │
                                     (Protobuf serialisation → binary bytes)
                                                                 │
◄────────────────────────── HTTP/2 response ─────────────────────
         │
         │ (Protobuf deserialisation)
         ▼
  TaskResponse(message="Task added successfully", task=Task(...))
         │
         ▼
  print(response.message)
```

Key observations:
- The data is binary throughout the network journey — never a human-readable format.
- Serialisation and deserialisation are handled entirely by the generated stub code.
- The server method signature (`request`, `context`) always matches what the proto file says the input should be.

---

## 8. Data Persistence Layer

In most toy gRPC examples, data lives in memory and is lost when the server restarts. This implementation adds a JSON file (`tasks.json`) as a simple persistence layer.

### Why JSON for Persistence?

While a production system would use a proper database (PostgreSQL, Redis, etc.), JSON files serve as a lightweight and transparent option for learning purposes. You can open the file and inspect the state at any time:

```json
{
  "counter": 3,
  "tasks": [
    {"id": 1, "title": "Buy milk", "completed": true},
    {"id": 2, "title": "Write report", "completed": false}
  ]
}
```

### The Serialisation Gap

Protobuf objects cannot be directly passed to `json.dump()` because they are not standard Python dicts or lists. `save_tasks()` bridges this by manually converting each `Task` object to a dict:

```python
{"id": t.id, "title": t.title, "completed": t.completed}
```

And `load_tasks()` reverses this using `**` unpacking:

```python
todo_pb2.Task(**t)   # t is a dict like {"id": 1, "title": "...", "completed": False}
```

This is equivalent to:

```python
todo_pb2.Task(id=1, title="Buy milk", completed=False)
```

### Thread Safety Note

In a multi-threaded server (max_workers=10), simultaneous RPC calls could corrupt `tasks.json` if two threads write at the same time. For a teaching demo this is acceptable, but production code would use locks (`threading.Lock`) or an atomic database transaction to prevent race conditions.

---

## 9. Running the Application

### Directory Structure

```
grpc_demo/
├── server/
│   ├── todo.proto          ← service definition
│   ├── todo_pb2.py         ← generated: message classes
│   ├── todo_pb2_grpc.py    ← generated: stub + servicer
│   ├── server.py           ← your implementation
│   ├── requirements.txt
│   └── setup.sh
├── client/
│   ├── todo.proto
│   ├── todo_pb2.py
│   ├── todo_pb2_grpc.py
│   ├── client.py           ← your implementation
│   ├── requirements.txt
│   └── setup.sh
└── README.md
```

### Step-by-Step

**1. Set up and start the server**
```bash
cd server
chmod +x setup.sh && ./setup.sh    # creates venv, installs packages, compiles .proto
source venv/bin/activate
python server.py                   # starts listening on port 50051
```

**2. Set up and start the client (in a new terminal)**
```bash
cd client
chmod +x setup.sh && ./setup.sh
source venv/bin/activate
python client.py                   # connects and presents the interactive menu
```

**3. Try restarting the server**  
Add a few tasks, stop the server with Ctrl+C, restart it, then list tasks from the client. You will see the tasks are still there — loaded from `tasks.json`.

### Port 50051

Port `50051` is the unofficial standard port for gRPC services (analogous to port `80` for HTTP). You can change it to any free port by updating both `server.add_insecure_port(...)` in `server.py` and `grpc.insecure_channel(...)` in `client.py`.

---

## 10. Summary and Key Takeaways

| Concept | Where It Appears | What It Does |
|---|---|---|
| `.proto` file | `todo.proto` | Single source of truth — defines messages and the service contract |
| `protoc` compiler | `setup.sh` | Generates `todo_pb2.py` and `todo_pb2_grpc.py` from the `.proto` |
| `TodoServiceServicer` | `todo_pb2_grpc.py` | Abstract base class the server must subclass |
| `TodoService` | `server.py` | Concrete implementation of the three RPC methods |
| `add_TodoServiceServicer_to_server` | `server.py` | Registers the implementation with the gRPC server |
| `grpc.server(ThreadPoolExecutor)` | `server.py` | Creates and configures the multithreaded gRPC server |
| `add_insecure_port` | `server.py` | Binds the server to a TCP port (no TLS) |
| `grpc.insecure_channel` | `client.py` | Opens a logical connection to the server |
| `TodoServiceStub` | `client.py` | Proxy object — makes remote calls look local |
| `stub.AddTask(request)` | `client.py` | Triggers serialisation → network → deserialisation transparently |
| `request`, `context` | every server method | gRPC injects the deserialized input and the call context |

### The Golden Rule

The `.proto` file is the contract. The server and client can be written in completely different languages, running on completely different machines, as long as they both follow the same `.proto`. This is the power of gRPC: **language-agnostic, strongly typed, high-performance remote procedure calls, with all the boilerplate generated for you.**
