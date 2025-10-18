# big-query-agent-optimizer

## Development Setup

* Install a local Python version (see `.python-version` 3.11.10)
  e.g. with pyenv: `pyenv install 3.11.10`, `pyenv global 3.11.10`
* Run `make dev-setup`

## Code quality

`make dev-setup` command defined in the `Makefile` is installing several automatic code quality
tools, configuration and definitions for which could be found in the `.pre-commit-config.yaml`
file.

Pre-commit hooks will be executed automatically on any invocation of the `git commit` command or
could manually be run via `make pre-commit`.

## Testing

Unit tests for the source code are located under `tests/src`, run

`make unit-tests`

in order to execute them with pytest.

## Dependency management

This project uses Pipenv for dependency management. To reinstall all dependencies
listed in the `Pipfile` execute:

```bash
pipenv install --dev
```

Note, that "[packages]" section contains the dependencies needed for the actual runtime
execution
of the code scheduling the pipelines or executing at pipeline runtime environment

"[dev-packages]" section contains the rest of the dependencies necessary to work with the
repository automation: code quality tools, unit test libraries, etc.

After installing or updating packages, please don't forget to commit the updated
lock file (`Pipfile.lock`) to the repository

```bash
pipenv lock
git add Pipfile.lock
```

##  SQL queries

###  1️⃣ List all orders with customer info
```bash
SELECT 
    o.o_orderkey,
    o.o_orderdate,
    c.c_custkey,
    c.c_name,
    c.c_nationkey
FROM orders o
JOIN customer c
  ON o.o_custkey = c.c_custkey
ORDER BY o.o_orderdate
LIMIT 100;
```

###  2️⃣ Count orders per customer
```bash
SELECT 
    c.c_custkey,
    c.c_name,
    COUNT(o.o_orderkey) AS total_orders
FROM customer c
LEFT JOIN orders o
  ON c.c_custkey = o.o_custkey
GROUP BY c.c_custkey, c.c_name
ORDER BY total_orders DESC
LIMIT 50;
```

###  3️⃣ Line items for each order
```bash
SELECT 
    l.l_orderkey,
    l.l_partkey,
    l.l_quantity,
    l.l_extendedprice,
    p.p_name
FROM lineitem l
JOIN part p
  ON l.l_partkey = p.p_partkey
ORDER BY l.l_orderkey
LIMIT 100;
```

###  4️⃣ Orders with line items and customer info
```bash
SELECT 
    o.o_orderkey,
    o.o_orderdate,
    c.c_name AS customer_name,
    l.l_partkey,
    l.l_quantity,
    l.l_extendedprice
FROM orders o
JOIN customer c
  ON o.o_custkey = c.c_custkey
JOIN lineitem l
  ON o.o_orderkey = l.l_orderkey
ORDER BY o.o_orderkey
LIMIT 100;
```

### 5️⃣ Parts sold per customer
```bash
SELECT
    c.c_custkey,
    c.c_name,
    p.p_partkey,
    p.p_name,
    SUM(l.l_quantity) AS total_quantity,
    SUM(l.l_extendedprice) AS total_sales
FROM customer c
JOIN orders o
  ON c.c_custkey = o.o_custkey
JOIN lineitem l
  ON o.o_orderkey = l.l_orderkey
JOIN part p
  ON l.l_partkey = p.p_partkey
GROUP BY c.c_custkey, c.c_name, p.p_partkey, p.p_name
ORDER BY total_sales DESC
LIMIT 50;
```