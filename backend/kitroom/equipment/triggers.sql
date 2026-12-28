-- The rules that no application code can go around.

-- 1. A movement moves the asset. It only fits if it continues exactly from the present state.
CREATE FUNCTION kitroom_apply_movement() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE equipment_asset
       SET state = NEW.to_state,
           holder_id = NEW.to_holder_id,
           location_id = NEW.to_location_id,
           last_seq = NEW.seq
     WHERE id = NEW.asset_id
       AND last_seq = NEW.seq - 1
       AND state = NEW.from_state
       AND holder_id IS NOT DISTINCT FROM NEW.from_holder_id
       AND location_id = NEW.from_location_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'movement % does not continue the history of asset %', NEW.seq, NEW.asset_id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END $$;

CREATE TRIGGER movement_applies AFTER INSERT ON equipment_movement
    FOR EACH ROW EXECUTE FUNCTION kitroom_apply_movement();

-- 2. The present state changes in no other way. Inside the trigger above the depth is 2.
CREATE FUNCTION kitroom_guard_asset() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF pg_trigger_depth() < 2 THEN
        RAISE EXCEPTION 'asset % changes its state only through a movement', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER asset_state_guard BEFORE UPDATE ON equipment_asset
    FOR EACH ROW
    WHEN ((OLD.state, OLD.holder_id, OLD.location_id, OLD.last_seq)
          IS DISTINCT FROM (NEW.state, NEW.holder_id, NEW.location_id, NEW.last_seq))
    EXECUTE FUNCTION kitroom_guard_asset();

-- 3. An asset without a first movement cannot be committed.
CREATE FUNCTION kitroom_asset_has_history() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM equipment_asset WHERE id = NEW.id AND last_seq = 0) THEN
        RAISE EXCEPTION 'asset % has no history', NEW.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER asset_has_history AFTER INSERT ON equipment_asset
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION kitroom_asset_has_history();

CREATE FUNCTION kitroom_new_asset_is_blank() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.last_seq <> 0 OR NEW.state <> 'new' THEN
        RAISE EXCEPTION 'a new asset gets its state from its first movement'
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER asset_starts_blank BEFORE INSERT ON equipment_asset
    FOR EACH ROW EXECUTE FUNCTION kitroom_new_asset_is_blank();

-- 4. History is only added to.
CREATE FUNCTION kitroom_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'rows of % are never changed or deleted', TG_TABLE_NAME
        USING ERRCODE = 'integrity_constraint_violation';
END $$;

CREATE TRIGGER movement_append_only BEFORE UPDATE OR DELETE ON equipment_movement
    FOR EACH ROW EXECUTE FUNCTION kitroom_append_only();
CREATE TRIGGER movement_no_truncate BEFORE TRUNCATE ON equipment_movement
    FOR EACH STATEMENT EXECUTE FUNCTION kitroom_append_only();

-- 5. A closed assignment is a signed paper. An open one keeps its thing and its person.
CREATE FUNCTION kitroom_guard_assignment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'DELETE' OR OLD.closed_at IS NOT NULL
       OR (OLD.asset_id, OLD.holder_id, OLD.issued_by_id, OLD.issued_at)
          IS DISTINCT FROM (NEW.asset_id, NEW.holder_id, NEW.issued_by_id, NEW.issued_at)
       OR (OLD.confirmed_at IS NOT NULL AND NEW.confirmed_at IS DISTINCT FROM OLD.confirmed_at)
    THEN
        RAISE EXCEPTION 'assignment % is signed and cannot be rewritten', OLD.id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NEW;
END $$;

CREATE TRIGGER assignment_guard BEFORE UPDATE OR DELETE ON equipment_assignment
    FOR EACH ROW EXECUTE FUNCTION kitroom_guard_assignment();

-- 6. The paper and the thing say the same. They change one after the other, so the comparison
--    waits for the end of the transaction.
CREATE FUNCTION kitroom_paper_matches_asset() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM equipment_asset a
          LEFT JOIN equipment_assignment s
                 ON s.asset_id = a.id AND s.status IN ('pending', 'active', 'returning')
         WHERE a.id = NEW.asset_id
           AND (CASE a.state WHEN 'awaiting' THEN 'pending' WHEN 'issued' THEN 'active'
                             WHEN 'returning' THEN 'returning' END IS DISTINCT FROM s.status
                OR (a.holder_id IS NOT NULL AND a.holder_id IS DISTINCT FROM s.holder_id))
    ) THEN
        RAISE EXCEPTION 'the hand-over does not match the state of asset %', NEW.asset_id
            USING ERRCODE = 'integrity_constraint_violation';
    END IF;
    RETURN NULL;
END $$;

CREATE CONSTRAINT TRIGGER assignment_matches_asset AFTER INSERT OR UPDATE ON equipment_assignment
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION kitroom_paper_matches_asset();
CREATE CONSTRAINT TRIGGER movement_matches_assignment AFTER INSERT ON equipment_movement
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION kitroom_paper_matches_asset();
