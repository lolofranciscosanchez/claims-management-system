package io.github.lolofranciscosanchez.claims;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.context.annotation.Bean;
import org.testcontainers.containers.PostgreSQLContainer;

/**
 * Starts a PostgreSQL container for integration tests.
 *
 * <p>{@code @ServiceConnection} tells Spring Boot to point the datasource at this
 * container (URL, user and password), so no datasource properties are needed.
 * The image matches the one in {@code docker-compose.yml}, so tests run against
 * the same database version as the application.
 *
 * <p>The container lives as long as the Spring test context. Spring caches contexts,
 * so test classes with the same setup (e.g. all {@code @SpringBootTest} classes)
 * share one container; a different setup such as {@code @JdbcTest} gets its own.
 */
@TestConfiguration(proxyBeanMethods = false)
public class TestcontainersConfiguration {

    @Bean
    @ServiceConnection
    PostgreSQLContainer<?> postgresContainer() {
        return new PostgreSQLContainer<>("postgres:16-alpine");
    }
}
