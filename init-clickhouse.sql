-- Create orders table
CREATE TABLE IF NOT EXISTS orders ( 
    o_orderkey INT,
    o_custkey INT,
    o_orderstatus String,
    o_totalprice DECIMAL(15, 2),
    o_orderdate Date,
    o_orderpriority String,
    o_clerk String,
    o_shippriority INT,
    o_comment String
) ENGINE = MergeTree()
ORDER BY o_orderkey;

-- Create lineitem table
CREATE TABLE IF NOT EXISTS lineitem (
    l_orderkey INT,
    l_partkey INT,
    l_suppkey INT,
    l_linenumber INT,
    l_quantity DECIMAL(15, 2),
    l_extendedprice DECIMAL(15, 2),
    l_discount DECIMAL(15, 2),
    l_tax DECIMAL(15, 2),
    l_returnflag String,
    l_linestatus String,
    l_shipdate Date,
    l_commitdate Date,
    l_receiptdate Date,
    l_shipinstruct String,
    l_shipmode String,
    l_comment String
) ENGINE = MergeTree()
ORDER BY (l_orderkey, l_linenumber);

-- Create customer table
CREATE TABLE IF NOT EXISTS customer (
    c_custkey INT,
    c_name String,
    c_address String,
    c_nationkey INT,
    c_phone String,
    c_acctbal DECIMAL(15, 2),
    c_mktsegment String,
    c_comment String
) ENGINE = MergeTree()
ORDER BY c_custkey;

-- Create part table
CREATE TABLE IF NOT EXISTS part (
    p_partkey INT,
    p_name String,
    p_mfgr String,
    p_brand String,
    p_type String,
    p_size INT,
    p_container String,
    p_retailprice DECIMAL(15, 2),
    p_comment String
) ENGINE = MergeTree()
ORDER BY p_partkey;