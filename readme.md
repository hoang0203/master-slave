# MSSQL Master-Slave & Backup Demo

This project demonstrates a High Availability (HA) Master-Slave database architecture with an automated backup strategy. 

**Tech Stack:** MSSQL, Docker, HAProxy, Consul (Registry), Python, Jinja2

---

## 🛠️ Prerequisites & Setup

### 1. Install Dependencies
Ensure you have Python installed, then install the required libraries:
`pip install -r requirements.txt`

### 2. Environment Variables (`.env`)
Create a `.env` file in your root directory. Below are the required configurations:

**Core Settings:**
* `DATA_BASE_PATH=D:/master-slave` : The local folder path where database data will be stored.
* `MSSQL_PASSWORD=SuperStrongPassword1!` : The SA admin password *(Recommend keeping this as is for the demo)*.
* `DB_NAME=master_slave_demo` : The target database for master-slave replication.
* `CLUSTER_NAME=AG_MasterSlave` : The name of the Availability Group cluster.

**Consul Configuration:**
* `CONSUL_INTERNAL_PORT=8500` : Port Consul uses inside the Docker network.
* `CONSUL_EXTERNAL_PORT=8500` : Port used to access Consul from your local machine.

**Node Defaults:**
* `NODE_NAME=sql_node` : Default node prefix.
* `NODE_IP=127.0.0.1` : Default IP.

**Docker & Network Paths:**
* `DOCKER_SHARE_PATH=/var/opt/mssql/shared` : Default shared path inside the container.
* `DOCKER_DATA_PATH=/var/opt/mssql/data` : Default data path inside the container.

**HAProxy Configuration:**
* `HA_INPUT_PORT=14340` : Local port to connect to HAProxy for **Write** operations (Primary).
* `HA_OUTPUT_PORT=1434` : Local port to connect to HAProxy for **Read** operations (Secondary).
* `HA_INTERNAL_WRITE_PORT=1433` : Internal Docker network port for HAProxy writing.
* `HA_INTERNAL_READ_PORT=1434` : Internal Docker network port for HAProxy reading.
* `GRACE_PERIOD_SECONDS=60` : The duration (in seconds) the watcher waits for other servers to reconnect.

### 3. Folder Structure Setup
Navigate to your defined `DATA_BASE_PATH` (e.g., `D:/master-slave`) and create the following structure:
1. Create a `shared` folder.
2. Inside the `shared` folder, create a `backup` subfolder.

### 4. Generate Database Nodes
You need to generate configuration files for your cluster nodes. Pick a unique node number and an available port, then run:

`python generate_node.py --nn <node_number> --p <port>`

*Example:* `python generate_node.py --nn 1 --p 14331`

Repeat this command for as many nodes as you want in your cluster.

---

## 🚀 Deployment

### 1. Run Core Services
Start the core infrastructure (Consul, HAProxy, Watcher, etc.):
`docker-compose -f docker-compose.core.yml up -d --build`

### 2. Run Database Nodes
Chain the generated Docker Compose files to start your SQL nodes simultaneously. 

*For example, if you generated 4 nodes (14331, 14332, 14333, 14334), run:*
`docker-compose -f docker-compose.node1.yml -f docker-compose.node2.yml -f docker-compose.node3.yml -f docker-compose.node4.yml up -d --build`

---

## 🧰 Additional Features

### Database Migrations
This project uses a Flyway-inspired concept for database migrations. To apply changes, ensure your SQL scripts are organized in the following directories:
* `sql/migrations`
* `sql/programmability/functions`
* `sql/programmability/views`
* `sql/programmability/procedures`

Once your SQL files are updated, apply the migrations by running:
`python migrate.py`

### Add a New Server to an Existing Cluster
If your cluster is already running and you want to scale up by adding a new slave node:
1. Generate the node config: `python generate_node.py --nn 5 --p 14335`
2. Spin up the container: `docker-compose -f docker-compose.node5.yml up -d --build`
3. Run the config script (where `--sv` is the `container_name` inside the generated yml file):
`python config_new_server.py --p 14335 --sv sql_node5`

### Restore a Dead Node
If a node fails and needs to be recovered:
1. Manually access the dead node and remove it from the cluster.
2. Extract the differential data to sync with the current Primary node.
3. Run the restoration script:
`python restore.py --p <port> --sv <server_name>`

### Clean Old Data (Hard Reset)
If you want to start over entirely (after turning off all containers and removing images), run this command to clean up leftover data:
`python clean_old_data.py`
