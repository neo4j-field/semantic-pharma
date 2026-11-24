// Read statements behind the five arm N tools (contracts/tools.md, C3).
// src/pharma_semantic/neo4j/tools.py runs them and shapes the results.
// Every value travels as a parameter. Current BOM edges are the COMPONENT_OF
// edges valid on $asOf: effFrom <= $asOf and effTo null or >= $asOf.

// name: layer_as_of
CYPHER 25
MATCH (l:Layer {name: $layer})
RETURN l.asOf AS asOf

// name: context_terms
// One row per concept with the words get_context matches a question against:
// its synonyms, its id prefixes and the names of its metrics, tables, data
// products and the reports that show its metrics.
CYPHER 25
MATCH (c:Concept)
RETURN c.name AS concept,
       coalesce(c.synonyms, []) AS synonyms,
       coalesce(c.idPrefixes, []) AS id_prefixes,
       COLLECT { MATCH (m:Metric)-[:MEASURES]->(c) RETURN m.name } AS metrics,
       COLLECT { MATCH (c)-[:MAPPED_TO]->(t:Table) RETURN t.name } AS tables,
       COLLECT { MATCH (p:DataProduct)-[:REALIZES]->(c) RETURN p.name } AS products,
       COLLECT {
         MATCH (r:Report)-[:HAS_METRIC]->(:Metric)-[:MEASURES]->(c)
         RETURN DISTINCT r.name
       } AS reports
ORDER BY concept

// name: context_concepts
// The concept's synonyms and id prefixes, the words a question may use for it.
// Every metric of the concept, ratified or not, with its status.
CYPHER 25
UNWIND $names AS conceptName
MATCH (c:Concept {name: conceptName})
RETURN c.id AS id,
       c.name AS name,
       c.area AS area,
       c.definition AS definition,
       coalesce(c.synonyms, []) AS synonyms,
       coalesce(c.idPrefixes, []) AS id_prefixes,
       COLLECT {
         MATCH (r:BusinessRule)-[:APPLIES_TO]->(c)
         WITH r ORDER BY r.id
         RETURN r {.id, .name, .owner, .text}
       } AS business_rules,
       COLLECT {
         MATCH (m:Metric)-[:MEASURES]->(c)
         WITH m ORDER BY m.name
         RETURN m {
           .name, .description, .expression, .status,
           ratified_by: m.ratifiedBy,
           variant_of: COLLECT {
             MATCH (m)-[:VARIANT_OF]->(v:Metric)
             WITH v ORDER BY v.name
             RETURN v.name
           },
           reported_in: COLLECT {
             MATCH (r:Report)-[:HAS_METRIC]->(m)
             WITH r ORDER BY r.name
             RETURN r.name
           }
         }
       } AS metrics,
       COLLECT {
         MATCH (c)-[:MAPPED_TO]->(t:Table)
         WITH t ORDER BY t.fqName
         RETURN {
           table: t.fqName,
           columns: COLLECT {
             MATCH (c)-[:MAPPED_TO]->(col:Column)<-[:HAS_COLUMN]-(t)
             WITH col ORDER BY col.ordinal
             RETURN col.name
           }
         }
       } AS maps_to

// name: context_products
CYPHER 25
UNWIND $names AS conceptName
MATCH (p:DataProduct)-[:REALIZES]->(:Concept {name: conceptName})
WITH DISTINCT p
RETURN p.id AS id,
       p.name AS name,
       p.owner AS owner,
       p.status AS status,
       p.description AS description,
       COLLECT {
         MATCH (p)-[:REALIZES]->(c:Concept)
         WITH c ORDER BY c.name
         RETURN c.name
       } AS realizes,
       COLLECT {
         MATCH (p)-[:INCLUDES]->(t:Table)
         WITH t ORDER BY t.fqName
         RETURN t.fqName
       } AS tables,
       COLLECT {
         MATCH (r:Report)-[:READS]->(:Table)<-[:INCLUDES]-(p)
         WITH DISTINCT r
         WITH r ORDER BY r.name
         RETURN r {.name, .owner, .description}
       } AS reports
ORDER BY name

// name: context_tables
// The named tables plus every deprecated or sandbox table they replace. A
// $ratified table lists each column that a $ratified metric is computed from or
// a policy restricts, with those metrics and policies. Other tables list none.
CYPHER 25
UNWIND $tables AS tableName
MATCH (t:Table {fqName: tableName})
OPTIONAL MATCH (old:Table)-[:REPLACED_BY]->(t)
WITH collect(DISTINCT t) + collect(DISTINCT old) AS found
UNWIND found AS t
WITH DISTINCT t
OPTIONAL MATCH (t)-[:REPLACED_BY]->(replacement:Table)
RETURN t.fqName AS table,
       t.platform AS platform,
       t.status AS status,
       replacement.fqName AS replaced_by,
       t.statusReason AS reason,
       t.description AS description,
       t.comment AS comment,
       COLLECT {
         MATCH (t)-[:HAS_COLUMN]->(col:Column)
         WHERE t.status = $ratified
         WITH col,
              COLLECT {
                MATCH (m:Metric {status: $ratified})-[:COMPUTED_FROM]->(col)
                WITH DISTINCT m ORDER BY m.name
                RETURN m.name
              } AS metrics,
              COLLECT {
                MATCH (p:Policy)-[:RESTRICTS]->(col)
                WITH DISTINCT p ORDER BY p.id
                RETURN {id: p.id, effect: p.effect}
              } AS policies
         WHERE metrics <> [] OR policies <> []
         WITH col, metrics, policies ORDER BY col.ordinal
         RETURN {column: col.name, metrics: metrics, policies: policies}
       } AS columns
ORDER BY table

// name: context_decisions
// Every prior decision with the artifacts it used. tools.py picks the relevant ones.
CYPHER 25
MATCH (d:DecisionTrace)
RETURN d.id AS id,
       d.question AS question,
       d.answer AS answer,
       d.role AS role,
       d.`when` AS `when`,
       COLLECT {
         MATCH (d)-[:USED]->(a)
         WITH coalesce(a.fqName, a.name) AS artifact ORDER BY artifact
         RETURN artifact
       } AS used,
       COLLECT {
         MATCH (d)-[:HAS_STEP]->(s:SqlStep)
         WITH s ORDER BY s.ordinal
         RETURN s {.platform, .sql}
       } AS sql
ORDER BY id

// name: table_descriptions
// Every table's curated description and warehouse comment. tools.py picks the
// description when there is one, else the comment, for list_tables and describe_table.
CYPHER 25
MATCH (t:Table)
RETURN t.fqName AS table,
       t.description AS description,
       t.comment AS comment
ORDER BY table

// name: supply_starting_materials
// What the supplier supplies, with every other supplier of the same material.
CYPHER 25
MATCH (s:Supplier {id: $supplierId})-[sup:SUPPLIES]->(m:Material)
WHERE $materialId IS NULL OR m.id = $materialId
RETURN m.id AS material,
       m.name AS name,
       sup.qualified AS qualified,
       COLLECT {
         MATCH (other:Supplier)-[x:SUPPLIES]->(m)
         WHERE other <> s
         WITH other, x ORDER BY other.id
         RETURN {supplier: other.id, qualified: x.qualified}
       } AS alternates,
       COUNT {
         MATCH (:Supplier)-[q:SUPPLIES]->(m)
         WHERE q.qualified
       } AS qualified_suppliers
ORDER BY material

// name: supply_supplier_exists
CYPHER 25
MATCH (s:Supplier {id: $supplierId})
RETURN s.id AS supplier

// name: supply_trace
// Shortest current-BOM paths from each starting material up to each finished good.
CYPHER 25
UNWIND $materials AS startId
MATCH (start:Material {id: startId})
MATCH p = ALL SHORTEST (start)(()-[r:COMPONENT_OF
    WHERE r.effFrom <= $asOf AND (r.effTo IS NULL OR r.effTo >= $asOf)]->()){1,10}
  (fg:Material {type: $finishedGoodType})
RETURN startId AS via_material,
       fg.id AS finished_good,
       fg.name AS name,
       fg.ndc AS ndc_dashed,
       COLLECT {
         MATCH (fg)-[:IS_PACKAGED_AS]->(pp:PackagedProduct)
         WITH pp ORDER BY pp.ndc11
         RETURN pp {.ndc11, .pack, .brand}
       } AS packs,
       length(p) AS depth,
       [n IN nodes(p) | n.id] AS path

// name: supply_single_source
// Materials with exactly one qualified supplier.
CYPHER 25
UNWIND $materials AS materialId
MATCH (m:Material {id: materialId})
WITH m, COLLECT {
  MATCH (s:Supplier)-[q:SUPPLIES]->(m)
  WHERE q.qualified
  WITH s ORDER BY s.id
  RETURN s.id
} AS qualifiedSuppliers
WHERE size(qualifiedSuppliers) = $singleSource
RETURN m.id AS material,
       m.name AS name,
       m.type AS type,
       qualifiedSuppliers[0] AS supplier
ORDER BY material

// name: supply_substitutes
CYPHER 25
UNWIND $brands AS brandName
MATCH (b:MedicinalProduct {name: brandName})-[s:APPROVED_SUBSTITUTE]->(sub:MedicinalProduct)
RETURN b.name AS brand, sub.name AS substitute, s.condition AS condition
ORDER BY brand, substitute

// name: supply_expired_edge_count
// How many BOM edges out of the traced materials ended before $asOf.
CYPHER 25
UNWIND $materials AS materialId
MATCH (m:Material {id: materialId})-[r:WAS_COMPONENT_OF|COMPONENT_OF]->(:Material)
WHERE r.effTo IS NOT NULL AND r.effTo < $asOf
RETURN count(r) AS expired

// name: material_types
CYPHER 25
UNWIND $materialIds AS materialId
MATCH (m:Material {id: materialId})
RETURN m.id AS material, m.type AS type

// name: lead_time_stages
// One row per material on the first shortest current-BOM path, with its
// material override and its material-type default.
CYPHER 25
MATCH (start:Material {id: $materialId})
MATCH (fg:Material {id: $finishedGood})
MATCH p = ALL SHORTEST (start)(()-[r:COMPONENT_OF
    WHERE r.effFrom <= $asOf AND (r.effTo IS NULL OR r.effTo >= $asOf)]->()){0,10}(fg)
WITH p, [n IN nodes(p) | n.id] AS ids
ORDER BY ids
LIMIT 1
UNWIND range(0, size(ids) - 1) AS position
WITH position, nodes(p)[position] AS m
OPTIONAL MATCH (m)-[:HAS_LEAD_TIME]->(o:LeadTime)
OPTIONAL MATCH (d:LeadTime {materialTyp: m.type})
RETURN position,
       m.id AS material,
       m.name AS name,
       m.type AS type,
       o {.transitDays, .makeDays, .qcDays, .note} AS override,
       d {.transitDays, .makeDays, .qcDays, .note} AS type_default
ORDER BY position

// name: reference_sets
CYPHER 25
MATCH (s:ReferenceSet)
RETURN s.name AS name, s.kind AS kind
ORDER BY name

// name: reference_imported
// Keys match without regard to case, here and in the warehouse sets below.
CYPHER 25
MATCH (:ReferenceSet {name: $setName})-[:HAS_ROW]->(r:ReferenceRow)
WHERE $key IS NULL OR toLower($key) IN [v IN r.keyValues | toLower(v)]
RETURN r.data AS data, r.ordinal AS ordinal
ORDER BY ordinal
LIMIT $limit

// name: reference_market_definition
CYPHER 25
MATCH (pp:PackagedProduct)-[:IN_MARKET]->(t:TherapeuticMarket)
WHERE $key IS NULL OR toLower(pp.brand) = toLower($key)
RETURN DISTINCT t.name AS market,
       pp.brand AS brand,
       pp.pack AS pack,
       pp.ndc11 AS ndc11,
       pp.companyProduct AS company_product
ORDER BY market, brand, ndc11
LIMIT $limit

// name: reference_reject_codes
CYPHER 25
MATCH (c:RejectCode)-[:IN_GROUP]->(g:RejectGroup)
WHERE $key IS NULL OR toLower(c.code) = toLower($key)
RETURN c.code AS code, c.description AS description, g.name AS reject_group
ORDER BY code
LIMIT $limit

// name: reference_channels
CYPHER 25
MATCH (c:Channel)
WHERE $key IS NULL OR toLower(c.code) = toLower($key)
RETURN c.code AS code, c.name AS name
ORDER BY code
LIMIT $limit

// name: reference_territories
CYPHER 25
MATCH (t:Territory)-[:IN_DISTRICT]->(d:District)
WHERE $key IS NULL OR toLower(t.id) = toLower($key)
RETURN t.id AS territory, t.name AS name, d.id AS district
ORDER BY territory
LIMIT $limit

// name: reference_ndc_crosswalk
CYPHER 25
MATCH (m:Material)-[x:IS_PACKAGED_AS]->(pp:PackagedProduct)
WHERE $key IS NULL OR toLower(pp.brand) = toLower($key)
RETURN m.id AS material_id,
       m.name AS material,
       x.ndc AS fabric_ndc,
       pp.ndc11 AS databricks_ndc11,
       pp.brand AS brand,
       pp.pack AS pack
ORDER BY material_id, databricks_ndc11
LIMIT $limit

// name: policy_tables
// Resolve each requested name against the lower-case aliases of every table.
// tools.py has already stripped quoting and whitespace and lower-cased the names.
CYPHER 25
UNWIND range(0, size($names) - 1) AS position
WITH position, $names[position] AS requested
OPTIONAL MATCH (t:Table)
  WHERE toLower(requested) IN t.aliases
RETURN position, requested, t.fqName AS table, t.status AS status
ORDER BY position

// name: policy_roles
CYPHER 25
MATCH (r:Role)
RETURN r.name AS role
ORDER BY role

// name: policy_rules
CYPHER 25
MATCH (p:Policy)
RETURN p.id AS policy,
       p.name AS name,
       p.effect AS effect,
       p.text AS text,
       p.sourceAgreement AS source_agreement,
       p.alternative AS alternative,
       p.purposes AS purposes,
       p.tableStatus AS table_status,
       COLLECT {
         MATCH (p)-[:RESTRICTS]->(t:Table)
         WITH t ORDER BY t.fqName
         RETURN t.fqName
       } AS tables,
       COLLECT {
         MATCH (p)-[:RESTRICTS]->(c:Column)
         WITH c ORDER BY c.fqName
         RETURN {table: c.table, column: c.name}
       } AS columns,
       COLLECT {
         MATCH (p)-[:APPLIES_TO]->(r:Role)
         WITH r ORDER BY r.name
         RETURN r.name
       } AS applies_to,
       COLLECT {
         MATCH (p)-[:PERMITS]->(r:Role)
         WITH r ORDER BY r.name
         RETURN r.name
       } AS permits
ORDER BY policy
