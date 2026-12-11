CREATE TABLE customers (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL CHECK (btrim(name) <> '')
);

CREATE TABLE recipients (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers (id),
    name text NOT NULL CHECK (btrim(name) <> ''),
    UNIQUE (customer_id, id)
);

CREATE TABLE transfers (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers (id),
    recipient_id integer NOT NULL,
    amount numeric(6, 2) NOT NULL CHECK (amount BETWEEN 10.00 AND 1000.00),
    fee numeric(5, 2) NOT NULL CHECK (fee = greatest(2.00, round(amount * 0.03, 2))),
    total numeric(6, 2) NOT NULL CHECK (total = amount + fee),
    status text NOT NULL DEFAULT 'PENDING'
        CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (customer_id, recipient_id) REFERENCES recipients (customer_id, id)
);

CREATE INDEX transfers_customer_history ON transfers (customer_id, created_at DESC, id DESC);
CREATE INDEX transfers_pending_created ON transfers (created_at) WHERE status = 'PENDING';
