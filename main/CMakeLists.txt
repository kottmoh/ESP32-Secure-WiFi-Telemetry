idf_component_register(SRCS "main.c" "protocol.c" "wire_rv32.S"
    INCLUDE_DIRS "." REQUIRES esp_wifi esp_event esp_netif nvs_flash
    mbedtls esp_timer esp_hw_support lwip)
