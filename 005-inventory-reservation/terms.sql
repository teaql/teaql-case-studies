CREATE EXTENSION vector;
CREATE TABLE passage (
  tenant text NOT NULL, contract text NOT NULL, revision integer NOT NULL,
  passage text NOT NULL, sku text NOT NULL, body text NOT NULL, embedding vector(3) NOT NULL,
  PRIMARY KEY (tenant, contract, revision, passage)
);
CREATE TABLE contract_reader (
  tenant text NOT NULL, contract text NOT NULL, revision integer NOT NULL, buyer text NOT NULL,
  PRIMARY KEY (tenant, contract, revision, buyer)
);
INSERT INTO passage VALUES
  ('CEDAR','C-17',3,'p2','SKU-WIDGET','Four units can be held for one purchasing day.','[0.8,0.6,0]'),
  ('CEDAR','C-17',2,'p1','SKU-WIDGET','Superseded purchasing terms.','[1,0,0]'),
  ('CEDAR','C-99',1,'p1','SKU-WIDGET','Private terms for the other buyer.','[0.999,0.001,0]'),
  ('MAPLE','M-88',8,'p1','SKU-WIDGET','Another tenant has a nearer passage.','[1,0,0]'),
  ('CEDAR','C-17',3,'p3','SKU-OTHER','Terms for a different item.','[1,0,0]');
INSERT INTO contract_reader VALUES
  ('CEDAR','C-17',3,'BUYER-A'), ('CEDAR','C-99',1,'BUYER-B'), ('MAPLE','M-88',8,'BUYER-A');
GRANT SELECT ON passage, contract_reader TO case005_terms_reader;
