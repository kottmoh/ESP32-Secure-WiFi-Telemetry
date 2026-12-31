#ifndef TELEMETRY_PROTOCOL_H
#define TELEMETRY_PROTOCOL_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#define ST_HEADER 12
#define ST_TAG 16
#define ST_MAX 64
#define ST_SESSION_LIMIT 4096
#define ST_CMD 1
#define ST_RESPONSE 2
#define ST_PORT 8765
#define ST_HELLO 36
#define ST_CHALLENGE 32
uint32_t wire_load_be32(const uint8_t *p);
uint32_t wire_seq_next(uint32_t previous, uint32_t received);
void wire_store_be32(uint8_t *p, uint32_t v);
int st_keys(const uint8_t psk[32], const uint8_t server[32], const uint8_t client[32], uint8_t keys[64]);
int st_header(const uint8_t h[ST_HEADER], uint8_t type, uint32_t last, uint32_t *seq, size_t *len);
int st_open(const uint8_t key[32], const uint8_t head[ST_HEADER], const uint8_t *cipher, size_t len, const uint8_t tag[ST_TAG], uint8_t *plain);
int st_seal(const uint8_t key[32], uint8_t type, uint32_t seq, const uint8_t *plain, size_t len, uint8_t *frame);
/* Known deterministic cross-language vector, run during startup. */
int st_selftest(void);
#endif
