-- Run after B imports rows containing explicit primary-key IDs.
-- Each sequence advances to the first value greater than the current maximum.

SET SERVEROUTPUT ON
SET FEEDBACK OFF
SET VERIFY OFF
WHENEVER SQLERROR EXIT SQL.SQLCODE

DECLARE
    PROCEDURE SYNC_SEQUENCE(
        P_SEQUENCE IN VARCHAR2,
        P_TABLE IN VARCHAR2,
        P_COLUMN IN VARCHAR2
    ) IS
        V_MAX NUMBER;
        V_NEXT NUMBER;
        V_SQL VARCHAR2(4000);
    BEGIN
        V_SQL := 'SELECT NVL(MAX(' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_COLUMN) ||
                 '), 0) FROM ' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_TABLE);
        EXECUTE IMMEDIATE V_SQL INTO V_MAX;

        LOOP
            EXECUTE IMMEDIATE
                'SELECT ' || DBMS_ASSERT.SIMPLE_SQL_NAME(P_SEQUENCE) || '.NEXTVAL FROM DUAL'
                INTO V_NEXT;
            EXIT WHEN V_NEXT > V_MAX;
        END LOOP;

        DBMS_OUTPUT.PUT_LINE(P_SEQUENCE || ' synced above ' || V_MAX);
    END;
BEGIN
    SYNC_SEQUENCE('SEQ_STATION', 'STATION', 'ID');
    SYNC_SEQUENCE('SEQ_BATCH', 'BATCH', 'ID');
    SYNC_SEQUENCE('SEQ_RELEASE', 'RELEASE', 'ID');
    SYNC_SEQUENCE('SEQ_NETWORK_LOG', 'NETWORK_LOG', 'ID');
END;
/
