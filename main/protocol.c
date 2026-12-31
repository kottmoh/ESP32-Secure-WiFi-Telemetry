#include "protocol.h"
#include <string.h>
#include "mbedtls/gcm.h"
#include "mbedtls/hkdf.h"
#include "mbedtls/platform_util.h"
#include "test_vector.h"

void wire_store_be32(uint8_t *p, uint32_t v) {
    p[0]=v>>24; p[1]=v>>16; p[2]=v>>8; p[3]=v;
}
int st_keys(const uint8_t psk[32], const uint8_t server[32], const uint8_t client[32], uint8_t keys[64]) {
    uint8_t salt[64]; memcpy(salt,server,32); memcpy(salt+32,client,32);
    const uint8_t info[]="esp32-c3-telemetry/v1";
    return mbedtls_hkdf(mbedtls_md_info_from_type(MBEDTLS_MD_SHA256),
                        salt,sizeof salt,psk,32,info,sizeof info-1,keys,64);
}
int st_header(const uint8_t h[ST_HEADER], uint8_t type, uint32_t last, uint32_t *seq, size_t *len) {
    if (h[0]!='S'||h[1]!='T'||h[2]!=1||h[3]!=type||h[10]||h[11]) return -1;
    uint32_t s=wire_load_be32(h+4);
    size_t n=((size_t)h[8]<<8)|h[9];
    if (!wire_seq_next(last,s)||s>ST_SESSION_LIMIT||n==0||n>ST_MAX) return -1;
    *seq=s; *len=n; return 0;
}
static void nonce(uint8_t n[12],const uint8_t h[ST_HEADER]) {
    memset(n,0,12); memcpy(n+8,h+4,4);
}
int st_open(const uint8_t key[32], const uint8_t head[ST_HEADER], const uint8_t *cipher, size_t len, const uint8_t tag[ST_TAG], uint8_t *plain) {
    if (!len || len>ST_MAX) return -1;
    uint8_t n[12]; nonce(n,head);
    mbedtls_gcm_context ctx; mbedtls_gcm_init(&ctx);
    int rc=mbedtls_gcm_setkey(&ctx,MBEDTLS_CIPHER_ID_AES,key,256);
    if (!rc) rc=mbedtls_gcm_auth_decrypt(&ctx,len,n,sizeof n,head,ST_HEADER,tag,ST_TAG,cipher,plain);
    mbedtls_gcm_free(&ctx);
    if (rc) mbedtls_platform_zeroize(plain,len);
    return rc;
}
int st_seal(const uint8_t key[32], uint8_t type, uint32_t seq, const uint8_t *plain, size_t len, uint8_t *frame) {
    if (!seq||seq>ST_SESSION_LIMIT||!len||len>ST_MAX||(type!=ST_CMD&&type!=ST_RESPONSE)) return -1;
    uint8_t *h=frame;
    h[0]='S'; h[1]='T'; h[2]=1; h[3]=type; wire_store_be32(h+4,seq);
    h[8]=len>>8; h[9]=len; h[10]=h[11]=0;
    uint8_t n[12]; nonce(n,h);
    mbedtls_gcm_context ctx; mbedtls_gcm_init(&ctx);
    int rc=mbedtls_gcm_setkey(&ctx,MBEDTLS_CIPHER_ID_AES,key,256);
    if (!rc) rc=mbedtls_gcm_crypt_and_tag(&ctx,MBEDTLS_GCM_ENCRYPT,len,n,sizeof n,h,ST_HEADER,plain,frame+ST_HEADER,ST_TAG,frame+ST_HEADER+len);
    mbedtls_gcm_free(&ctx);
    return rc;
}
int st_selftest(void) {
    uint8_t keys[64], out[ST_HEADER+ST_MAX+ST_TAG], plain[ST_MAX];
    uint32_t seq; size_t len;
    int rc=-1;
    if (st_keys(V_PSK,V_SERVER,V_CLIENT,keys)||memcmp(keys,V_KEYS,64)) goto end;
    if (st_seal(keys,ST_CMD,1,V_PLAIN,sizeof V_PLAIN,out)||memcmp(out,V_FRAME,sizeof V_FRAME)) goto end;
    if (st_header(out,ST_CMD,0,&seq,&len)||seq!=1||len!=sizeof V_PLAIN) goto end;
    if (st_open(keys,out,out+ST_HEADER,len,out+ST_HEADER+len,plain)||memcmp(plain,V_PLAIN,len)) goto end;
    out[ST_HEADER+len]^=1;
    if (st_open(keys,out,out+ST_HEADER,len,out+ST_HEADER+len,plain)==0) goto end;
    if (st_header(out,ST_CMD,1,&seq,&len)==0) goto end;
    rc=0;
end:
    mbedtls_platform_zeroize(keys,sizeof keys); mbedtls_platform_zeroize(plain,sizeof plain);
    return rc;
}

