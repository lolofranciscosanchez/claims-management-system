package io.github.lolofranciscosanchez.claims.common;

import static java.util.stream.Collectors.counting;
import static java.util.stream.Collectors.groupingBy;
import static java.util.stream.Collectors.toSet;
import static org.assertj.core.api.Assertions.assertThat;

import io.github.lolofranciscosanchez.claims.TestcontainersConfiguration;
import java.time.Duration;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.ZonedDateTime;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.jdbc.AutoConfigureTestDatabase;
import org.springframework.boot.test.autoconfigure.jdbc.JdbcTest;
import org.springframework.context.annotation.Import;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;

/**
 * Checks that the demo data (db/seed/R__demo_data.sql, loaded with the "dev"
 * profile) follows the business rules, because the SQL queries and reports are
 * written against it.
 *
 * <p>The tests read the rows with simple SELECTs and check them in Java, so
 * they do not contain the analytical queries of database/queries/.
 */
@JdbcTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
@Import(TestcontainersConfiguration.class)
@ActiveProfiles("dev")
class SeedDataTest {

    private static final ZoneId BUENOS_AIRES = ZoneId.of("America/Argentina/Buenos_Aires");

    /** The demo data describes the company as of this moment. */
    private static final OffsetDateTime SNAPSHOT = OffsetDateTime.parse("2026-11-30T18:00:00-03:00");
    private static final OffsetDateTime FIRST_DAY = OffsetDateTime.parse("2026-06-01T00:00:00-03:00");

    /** Argentine national holidays (Nager.Date, 2026/AR) from June on; same list as the generator. */
    private static final Set<LocalDate> HOLIDAYS = Set.of(
            LocalDate.of(2026, 6, 15), LocalDate.of(2026, 6, 20), LocalDate.of(2026, 7, 9),
            LocalDate.of(2026, 8, 17), LocalDate.of(2026, 10, 12), LocalDate.of(2026, 11, 23),
            LocalDate.of(2026, 12, 8), LocalDate.of(2026, 12, 25));

    /** BR-01: SLA business hours by priority. */
    private static final Map<String, Integer> SLA_HOURS = Map.of("CRITICAL", 8, "HIGH", 24, "MEDIUM", 48, "LOW", 72);

    /** Valid transitions of the state diagram (SRS 2.3). */
    private static final Map<String, Set<String>> TRANSITIONS = Map.of(
            "OPEN", Set.of("ASSIGNED", "REJECTED"),
            "ASSIGNED", Set.of("IN_PROGRESS"),
            "IN_PROGRESS", Set.of("PENDING_CUSTOMER", "RESOLVED"),
            "PENDING_CUSTOMER", Set.of("IN_PROGRESS"),
            "RESOLVED", Set.of("CLOSED", "IN_PROGRESS"),
            "CLOSED", Set.of(),
            "REJECTED", Set.of());

    private static final Set<String> FINAL_STATUSES = Set.of("CLOSED", "REJECTED");

    record Claim(long id, long customerId, long serviceId, long categoryId, String department,
                 Long assignedEmployeeId, String priority, OffsetDateTime slaDueAt, Integer rating) {
    }

    record Period(long claimId, String status, OffsetDateTime startedAt, OffsetDateTime endedAt) {
    }

    record Employee(long id, String role, String department, boolean active) {
    }

    @Autowired
    private JdbcTemplate jdbc;

    private List<Claim> claims;
    private Map<Long, List<Period>> historyByClaim;
    private Map<Long, Employee> employees;

    @BeforeEach
    void loadSeedData() {
        claims = jdbc.query("""
                SELECT c.id, c.customer_id, c.customer_service_id, c.category_id, d.code AS department,
                       c.assigned_employee_id, c.priority, c.sla_due_at, c.rating
                FROM claim c
                JOIN claim_category cc ON cc.id = c.category_id
                JOIN department d ON d.id = cc.department_id
                ORDER BY c.id""",
                (rs, row) -> new Claim(rs.getLong("id"), rs.getLong("customer_id"), rs.getLong("customer_service_id"),
                        rs.getLong("category_id"), rs.getString("department"),
                        rs.getObject("assigned_employee_id", Long.class), rs.getString("priority"),
                        rs.getObject("sla_due_at", OffsetDateTime.class), rs.getObject("rating", Integer.class)));

        historyByClaim = new HashMap<>();
        jdbc.query("""
                SELECT h.claim_id, s.code, h.started_at, h.ended_at
                FROM claim_status_history h
                JOIN status s ON s.id = h.status_id
                ORDER BY h.claim_id, h.started_at""",
                (rs, row) -> new Period(rs.getLong("claim_id"), rs.getString("code"),
                        rs.getObject("started_at", OffsetDateTime.class), rs.getObject("ended_at", OffsetDateTime.class)))
                .forEach(period -> historyByClaim.computeIfAbsent(period.claimId(), id -> new ArrayList<>()).add(period));

        employees = new HashMap<>();
        jdbc.query("""
                SELECT e.id, e.role, d.code AS department, e.active
                FROM employee e
                JOIN department d ON d.id = e.department_id""",
                (rs, row) -> new Employee(rs.getLong("id"), rs.getString("role"), rs.getString("department"),
                        rs.getBoolean("active")))
                .forEach(employee -> employees.put(employee.id(), employee));
    }

    // --- volumes -----------------------------------------------------------------

    @Test
    void loadsTheExpectedVolumes() {
        assertThat(count("SELECT count(*) FROM customer")).isEqualTo(50);
        assertThat(count("SELECT count(*) FROM employee")).isEqualTo(10);
        assertThat(claims).hasSizeBetween(290, 310);
        assertThat(count("SELECT count(*) FROM claim_comment")).isGreaterThan(100);
        assertThat(jdbc.queryForList("""
                SELECT count(*) FROM customer_service GROUP BY customer_id""", Long.class))
                .allSatisfy(services -> assertThat(services).isBetween(1L, 3L));
        assertThat(jdbc.queryForList("SELECT DISTINCT status FROM customer_service", String.class))
                .containsExactlyInAnyOrder("ACTIVE", "SUSPENDED", "CANCELLED");
    }

    @Test
    void eachDepartmentHasOneSupervisorAndThereIsOneInactiveAgent() {
        Map<String, Long> supervisors = employees.values().stream()
                .filter(e -> e.role().equals("SUPERVISOR"))
                .collect(groupingBy(Employee::department, counting()));
        assertThat(supervisors).containsOnly(Map.entry("TECH", 1L), Map.entry("BILLING", 1L), Map.entry("SALES", 1L));
        assertThat(employees.values()).filteredOn(e -> !e.active())
                .singleElement().extracting(Employee::role).isEqualTo("AGENT");
    }

    // --- business rules ----------------------------------------------------------

    @Test
    void historyFollowsTheStateDiagramWithContiguousPeriods() {
        for (Claim claim : claims) {
            List<Period> history = historyByClaim.get(claim.id());

            assertThat(history.get(0).status()).as("claim %d starts OPEN", claim.id()).isEqualTo("OPEN");
            for (int i = 1; i < history.size(); i++) {
                Period previous = history.get(i - 1);
                Period current = history.get(i);
                assertThat(TRANSITIONS.get(previous.status()))
                        .as("claim %d: %s -> %s", claim.id(), previous.status(), current.status())
                        .contains(current.status());
                // BR-06: the previous period ends exactly when the next one starts.
                assertThat(previous.endedAt()).as("claim %d period %d", claim.id(), i)
                        .isEqualTo(current.startedAt());
            }
            assertThat(history.get(history.size() - 1).endedAt()).as("claim %d current status", claim.id()).isNull();
        }
    }

    @Test
    void everythingHappensBetweenJuneAndTheSnapshot() {
        historyByClaim.values().stream().flatMap(List::stream).forEach(period ->
                assertThat(period.startedAt()).isBetween(FIRST_DAY, SNAPSHOT));
        assertThat(jdbc.queryForList("SELECT created_at FROM claim_comment", OffsetDateTime.class))
                .allSatisfy(createdAt -> assertThat(createdAt).isBetween(FIRST_DAY, SNAPSHOT));
    }

    @Test
    void assignedAgentBelongsToTheCategoryDepartment() {
        for (Claim claim : claims) {
            boolean wasAssigned = statuses(claim).contains("ASSIGNED");
            if (!wasAssigned) {
                assertThat(claim.assignedEmployeeId()).as("claim %d was never assigned", claim.id()).isNull();
                continue;
            }
            Employee agent = employees.get(claim.assignedEmployeeId());
            // BR-02
            assertThat(agent.role()).as("claim %d", claim.id()).isEqualTo("AGENT");
            assertThat(agent.department()).as("claim %d", claim.id()).isEqualTo(claim.department());
            // An agent who left the company has no open claims.
            if (!agent.active()) {
                assertThat(FINAL_STATUSES).as("claim %d of an inactive agent", claim.id()).contains(currentStatus(claim));
            }
        }
    }

    @Test
    void noMoreThanThreeOpenClaimsPerCustomerServiceAndCategory() {
        // BR-03, checked at the moment each claim was opened.
        for (Claim claim : claims) {
            OffsetDateTime openedAt = openedAt(claim);
            long alreadyOpen = claims.stream()
                    .filter(other -> other.id() != claim.id())
                    .filter(other -> other.customerId() == claim.customerId()
                            && other.serviceId() == claim.serviceId()
                            && other.categoryId() == claim.categoryId())
                    .filter(other -> openedAt(other).isBefore(openedAt))
                    .filter(other -> finishedAt(other) == null || finishedAt(other).isAfter(openedAt))
                    .count();
            assertThat(alreadyOpen).as("open claims when claim %d was opened", claim.id()).isLessThan(3);
        }
    }

    @Test
    void claimServiceBelongsToTheCustomerAndIsNotCancelled() {
        // BR-07. Ownership is also guaranteed by the composite foreign key. The schema only
        // keeps the current service status, so the seed never uses CANCELLED services.
        assertThat(count("""
                SELECT count(*)
                FROM claim c
                JOIN customer_service cs ON cs.id = c.customer_service_id
                WHERE cs.customer_id <> c.customer_id OR cs.status = 'CANCELLED'""")).isZero();
        Map<Long, LocalDate> serviceStartDates = new HashMap<>();
        jdbc.query("SELECT id, start_date FROM customer_service", rs -> {
            serviceStartDates.put(rs.getLong("id"), rs.getObject("start_date", LocalDate.class));
        });
        for (Claim claim : claims) {
            LocalDate openedOn = openedAt(claim).atZoneSameInstant(BUENOS_AIRES).toLocalDate();
            assertThat(serviceStartDates.get(claim.serviceId()))
                    .as("service of claim %d started before the claim", claim.id()).isBeforeOrEqualTo(openedOn);
        }
    }

    @Test
    void slaDueDateFollowsBusinessHours() {
        for (Claim claim : claims) {
            OffsetDateTime expected = addBusinessHours(openedAt(claim), SLA_HOURS.get(claim.priority()));
            assertThat(claim.slaDueAt()).as("SLA of claim %d", claim.id()).isAtSameInstantAs(expected);
        }
    }

    @Test
    void onlyClosedClaimsHaveARating() {
        assertThat(claims).filteredOn(claim -> claim.rating() != null)
                .isNotEmpty()
                .allSatisfy(claim -> assertThat(currentStatus(claim)).isEqualTo("CLOSED"));
    }

    // --- data that makes the reports interesting -----------------------------------

    @Test
    void thereIsAMixOfCurrentStatusesAndSomeOpenClaimsArePastTheirSla() {
        assertThat(claims.stream().map(this::currentStatus).collect(toSet()))
                .containsExactlyInAnyOrder("OPEN", "ASSIGNED", "IN_PROGRESS", "PENDING_CUSTOMER",
                        "RESOLVED", "CLOSED", "REJECTED");
        long openPastSla = claims.stream()
                .filter(claim -> !FINAL_STATUSES.contains(currentStatus(claim)))
                .filter(claim -> claim.slaDueAt().isBefore(SNAPSHOT))
                .count();
        assertThat(openPastSla).isGreaterThanOrEqualTo(10);
    }

    @Test
    void departmentsHaveClearlyDifferentResolutionTimes() {
        // Average hours from opening to the first RESOLVED, per department.
        Map<String, Double> averageHours = new HashMap<>();
        for (String department : List.of("TECH", "BILLING", "SALES")) {
            averageHours.put(department, claims.stream()
                    .filter(claim -> claim.department().equals(department) && firstResolvedAt(claim) != null)
                    .mapToDouble(claim -> Duration.between(openedAt(claim), firstResolvedAt(claim)).toMinutes() / 60.0)
                    .average().orElseThrow());
        }
        assertThat(averageHours.get("TECH")).isGreaterThan(averageHours.get("BILLING") * 1.5);
        assertThat(averageHours.get("BILLING")).isGreaterThan(averageHours.get("SALES") * 1.5);
    }

    @Test
    void workloadIsUnevenBetweenAgents() {
        Map<Long, Long> claimsPerAgent = claims.stream()
                .filter(claim -> claim.assignedEmployeeId() != null)
                .collect(groupingBy(Claim::assignedEmployeeId, counting()));
        long busiest = claimsPerAgent.values().stream().mapToLong(Long::longValue).max().orElseThrow();
        long quietest = claimsPerAgent.values().stream().mapToLong(Long::longValue).min().orElseThrow();
        assertThat(busiest).isGreaterThanOrEqualTo(3 * quietest);
    }

    @Test
    void someCustomersOpenMoreThanThreeClaimsInThirtyDays() {
        Map<Long, List<OffsetDateTime>> openingsByCustomer = new HashMap<>();
        claims.forEach(claim -> openingsByCustomer
                .computeIfAbsent(claim.customerId(), id -> new ArrayList<>()).add(openedAt(claim)));

        long repeatedCustomers = openingsByCustomer.values().stream()
                .filter(openings -> openings.stream().anyMatch(start -> openings.stream()
                        .filter(other -> !other.isBefore(start) && other.isBefore(start.plusDays(30)))
                        .count() > 3))
                .count();
        assertThat(repeatedCustomers).isGreaterThanOrEqualTo(3);
    }

    // --- helpers -----------------------------------------------------------------

    private long count(String sql) {
        return jdbc.queryForObject(sql, Long.class);
    }

    private List<String> statuses(Claim claim) {
        return historyByClaim.get(claim.id()).stream().map(Period::status).toList();
    }

    private String currentStatus(Claim claim) {
        List<Period> history = historyByClaim.get(claim.id());
        return history.get(history.size() - 1).status();
    }

    private OffsetDateTime openedAt(Claim claim) {
        return historyByClaim.get(claim.id()).get(0).startedAt();
    }

    /** When the claim reached CLOSED or REJECTED, or null if it is still open. */
    private OffsetDateTime finishedAt(Claim claim) {
        List<Period> history = historyByClaim.get(claim.id());
        Period last = history.get(history.size() - 1);
        return FINAL_STATUSES.contains(last.status()) ? last.startedAt() : null;
    }

    private OffsetDateTime firstResolvedAt(Claim claim) {
        return historyByClaim.get(claim.id()).stream()
                .filter(period -> period.status().equals("RESOLVED"))
                .map(Period::startedAt)
                .findFirst().orElse(null);
    }

    /**
     * SLA due date (BR-01) as defined in docs/process/flowchart-sla-calculation:
     * business days count their full 24 hours, in Buenos Aires time; weekends and
     * national holidays are skipped.
     */
    private static OffsetDateTime addBusinessHours(OffsetDateTime start, int hours) {
        ZonedDateTime cursor = start.atZoneSameInstant(BUENOS_AIRES);
        Duration remaining = Duration.ofHours(hours);
        while (true) {
            ZonedDateTime startOfNextDay = cursor.toLocalDate().plusDays(1).atStartOfDay(BUENOS_AIRES);
            if (!isBusinessDay(cursor.toLocalDate())) {
                cursor = startOfNextDay;
                continue;
            }
            Duration leftToday = Duration.between(cursor, startOfNextDay);
            if (remaining.compareTo(leftToday) <= 0) {
                return cursor.plus(remaining).toOffsetDateTime();
            }
            remaining = remaining.minus(leftToday);
            cursor = startOfNextDay;
        }
    }

    private static boolean isBusinessDay(LocalDate day) {
        return day.getDayOfWeek().getValue() <= 5 && !HOLIDAYS.contains(day);
    }
}
