package io.github.lolofranciscosanchez.claims;

import org.junit.jupiter.api.Test;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.context.annotation.Import;

@SpringBootTest
@Import(TestcontainersConfiguration.class)
class ClaimsApplicationTests {

    @Test
    void contextLoads() {
        // Verifies that the Spring context starts and Flyway migrations run successfully.
    }
}
