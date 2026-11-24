-- OneLake connection for catalog federation (Open 2).
-- Connection options cannot be changed later. To change them, drop and recreate.
-- Needs CREATE CONNECTION on the metastore, and a SQL warehouse on 2025.40 or later.
CREATE CONNECTION {{DATABRICKS_ONELAKE_CONNECTION}} TYPE onelake
OPTIONS (workspace '{{FABRIC_WORKSPACE_ID}}', credential '{{DATABRICKS_ONELAKE_CREDENTIAL}}');
