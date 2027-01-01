-- Everything here is derived from the source dataset, so ingestion rebuilds it from scratch.
CREATE EXTENSION IF NOT EXISTS vector;

DROP TABLE IF EXISTS reviews;
DROP TABLE IF EXISTS products;

CREATE TABLE products (
    id           text PRIMARY KEY,
    title        text NOT NULL,
    brand        text,
    category     text NOT NULL,
    price_usd    double precision CHECK (price_usd > 0),
    rating       double precision NOT NULL,
    review_count integer NOT NULL
);

CREATE TABLE reviews (
    id          text PRIMARY KEY,
    product_id  text NOT NULL REFERENCES products (id),
    rating      smallint NOT NULL CHECK (rating BETWEEN 1 AND 5),
    title       text NOT NULL,
    text        text NOT NULL,
    skin_types  text[] NOT NULL,
    reviewed_on date NOT NULL,
    search      tsvector NOT NULL,
    embedding   vector(384) NOT NULL
);

-- Keep vectors inline: the dense search is an exact scan, and TOAST lookups would dominate it.
ALTER TABLE reviews ALTER COLUMN embedding SET STORAGE PLAIN;

CREATE INDEX reviews_search_idx ON reviews USING gin (search);
CREATE INDEX reviews_product_idx ON reviews (product_id);
