-- A closed count is a signed paper: neither it nor its lines change afterwards.
CREATE FUNCTION kitroom_guard_stocktake() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status <> 'counting' THEN
        RAISE EXCEPTION 'stocktake % is closed', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN CASE TG_OP WHEN 'DELETE' THEN OLD ELSE NEW END;
END $$;

CREATE TRIGGER stocktake_guard BEFORE UPDATE OR DELETE ON stocktakes_stocktake
    FOR EACH ROW EXECUTE FUNCTION kitroom_guard_stocktake();

CREATE FUNCTION kitroom_guard_stocktake_item() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    -- NEW is empty for DELETE and OLD for INSERT. A line may not leave or enter a closed count.
    closed bigint := (
        SELECT id FROM stocktakes_stocktake
         WHERE id IN (NEW.stocktake_id, OLD.stocktake_id) AND status <> 'counting' LIMIT 1
    );
BEGIN
    IF closed IS NOT NULL THEN
        RAISE EXCEPTION 'stocktake % is closed', closed
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN CASE TG_OP WHEN 'DELETE' THEN OLD ELSE NEW END;
END $$;

CREATE TRIGGER stocktake_item_guard BEFORE INSERT OR UPDATE OR DELETE ON stocktakes_stocktakeitem
    FOR EACH ROW EXECUTE FUNCTION kitroom_guard_stocktake_item();

CREATE TRIGGER stocktake_no_truncate BEFORE TRUNCATE ON stocktakes_stocktake
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER stocktake_item_no_truncate BEFORE TRUNCATE ON stocktakes_stocktakeitem
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();
