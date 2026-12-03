package io.github.lolofranciscosanchez.claims.common;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import io.github.lolofranciscosanchez.claims.TestcontainersConfiguration;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.jdbc.JdbcTest;
import org.springframework.context.annotation.Import;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.jdbc.core.JdbcTemplate;

/**
 * Verifies the constraints of the V1 Flyway migration against real PostgreSQL.
 *
 * <p>{@code @JdbcTest} starts only the JDBC and Flyway parts of Spring Boot and runs
 * each test in a transaction that is rolled back at the end, so tests do not see
 * each other's data. {@code replace = NONE} keeps the Testcontainers database
 * instead of replacing it with an embedded one.
 */
@JdbcTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Import(TestcontainersConfiguration.class)
class SchemaConstraintsTest {

    private static final OffsetDateTime T0 = OffsetDateTime.of(2026, 12, 1, 9, 0, 0, 0, ZoneOffset.UTC);

    @Autowired
    private JdbcTemplate jdbc;

    private long customerId;
    private long serviceId;
    private long categoryId;
    private int claimCounter;

    @BeforeEach
    void insertCustomerWithService() {
        // Catalogs come from the reference data migration (V2).
        long serviceTypeId = queryForId("SELECT id FROM service_type WHERE name = 'MOBILE'");
        categoryId = queryForId("SELECT id FROM claim_category WHERE code = 'NO_SIGNAL'");
        customerId = insertCustomer("30111222");
        serviceId = queryForId("""
                INSERT INTO customer_service (customer_id, service_type_id, line_or_account_number, start_date)
                VALUES (?, ?, '1155550001', DATE '2025-01-10') RETURNING id""", customerId, serviceTypeId);
    }

    @Test
    void statusTableContainsTheSevenLifeCycleStatuses() {
        List<String> codes = jdbc.queryForList("SELECT code FROM status ORDER BY id", String.class);

        assertThat(codes).containsExactly(
                "OPEN", "ASSIGNED", "REJECTED", "IN_PROGRESS", "PENDING_CUSTOMER", "RESOLVED", "CLOSED");
    }

    @Test
    void referenceDataIsLoadedButDemoDataIsNot() {
        assertThat(count("service_type")).isEqualTo(4);
        assertThat(count("department")).isEqualTo(3);
        assertThat(count("claim_category")).isEqualTo(10);
        // Without the "dev" profile, db/seed is not read. Only the customer created
        // in @BeforeEach exists, and there are no employees or claims.
        assertThat(count("customer")).isEqualTo(1);
        assertThat(count("employee")).isZero();
        assertThat(count("claim")).isZero();
    }

    @Test
    void claimCanHaveOnlyOneCurrentStatus() {
        long claimId = insertClaim(customerId, serviceId);
        insertHistory(claimId, "OPEN", T0, null);

        assertThatThrownBy(() -> insertHistory(claimId, "ASSIGNED", T0.plusHours(1), null))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("uk_claim_status_history_current");
    }

    @Test
    void closedPeriodsAndOneCurrentStatusAreAllowed() {
        long claimId = insertClaim(customerId, serviceId);
        insertHistory(claimId, "OPEN", T0, T0.plusHours(1));
        insertHistory(claimId, "ASSIGNED", T0.plusHours(1), T0.plusHours(2));

        assertThatCode(() -> insertHistory(claimId, "IN_PROGRESS", T0.plusHours(2), null))
                .doesNotThrowAnyException();
    }

    @Test
    void periodMustEndAfterItStarts() {
        long claimId = insertClaim(customerId, serviceId);

        assertThatThrownBy(() -> insertHistory(claimId, "OPEN", T0, T0))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("ck_claim_status_history_period");
    }

    @Test
    void claimCannotReferenceAServiceOfAnotherCustomer() {
        long otherCustomerId = insertCustomer("30999888");

        // BR-07: serviceId belongs to customerId, not to otherCustomerId.
        assertThatThrownBy(() -> insertClaim(otherCustomerId, serviceId))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("fk_claim_customer_service");
    }

    @Test
    void ratingMustBeBetweenOneAndFive() {
        long claimId = insertClaim(customerId, serviceId);

        assertThatThrownBy(() -> jdbc.update("UPDATE claim SET rating = 6 WHERE id = ?", claimId))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("ck_claim_rating");
    }

    @Test
    void priorityMustBeAKnownValue() {
        long claimId = insertClaim(customerId, serviceId);

        assertThatThrownBy(() -> jdbc.update("UPDATE claim SET priority = 'URGENT' WHERE id = ?", claimId))
                .isInstanceOf(DataIntegrityViolationException.class)
                .hasMessageContaining("ck_claim_priority");
    }

    // --- helpers -----------------------------------------------------------------

    /** Runs a query that returns one id (INSERT ... RETURNING id, or SELECT id). */
    private long queryForId(String sql, Object... args) {
        return jdbc.queryForObject(sql, Long.class, args);
    }

    private long count(String table) {
        return jdbc.queryForObject("SELECT count(*) FROM " + table, Long.class);
    }

    private long insertCustomer(String documentNumber) {
        return queryForId("""
                INSERT INTO customer (document_number, full_name, email)
                VALUES (?, 'Test Customer', 'customer@example.com') RETURNING id""", documentNumber);
    }

    private long insertClaim(long claimCustomerId, long customerServiceId) {
        claimCounter++;
        String claimNumber = "CLM-2026-%06d".formatted(claimCounter);
        return queryForId("""
                INSERT INTO claim (claim_number, customer_id, customer_service_id, category_id,
                                   description, priority, sla_due_at)
                VALUES (?, ?, ?, ?, 'No signal at home', 'HIGH', ?)
                RETURNING id""", claimNumber, claimCustomerId, customerServiceId, categoryId, T0.plusDays(1));
    }

    private void insertHistory(long claimId, String statusCode, OffsetDateTime startedAt, OffsetDateTime endedAt) {
        jdbc.update("""
                INSERT INTO claim_status_history (claim_id, status_id, started_at, ended_at, changed_by)
                VALUES (?, (SELECT id FROM status WHERE code = ?), ?, ?, 'test')""",
                claimId, statusCode, startedAt, endedAt);
    }
}
