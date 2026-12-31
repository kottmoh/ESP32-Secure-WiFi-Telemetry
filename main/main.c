#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <sys/time.h>
#include <unistd.h>
#include "lwip/inet.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "nvs_flash.h"
#include "mbedtls/platform_util.h"
#include "protocol.h"

static const char *TAG="telemetry";
static EventGroupHandle_t events;
#define ONLINE BIT0
static uint8_t mode;
static int hexval(char c) {
    if (c>='0'&&c<='9') return c-'0';
    if (c>='a'&&c<='f') return c-'a'+10;
    if (c>='A'&&c<='F') return c-'A'+10;
    return -1;
}
static bool load_psk(uint8_t psk[32]) {
    const char *s=CONFIG_TELEMETRY_PSK_HEX;
    if(strlen(s)!=64) return false;
    uint8_t any=0;
    for(int i=0;i<32;i++) {
        int a=hexval(s[2*i]),b=hexval(s[2*i+1]);
        if(a<0||b<0) return false;
        psk[i]=(a<<4)|b; any|=psk[i];
    }
    return any!=0;
}
static void wifi_event(void *arg, esp_event_base_t base,int32_t id,void *data) {
    if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_START) esp_wifi_connect();
    else if(base==WIFI_EVENT&&id==WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(events,ONLINE); esp_wifi_connect();
    } else if(base==IP_EVENT&&id==IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e=data;
        ESP_LOGI(TAG,"IPv4 " IPSTR,IP2STR(&e->ip_info.ip));
        xEventGroupSetBits(events,ONLINE);
    }
}
static void wifi_init(void) {
    events=xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg=WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT,ESP_EVENT_ANY_ID,wifi_event,NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT,IP_EVENT_STA_GOT_IP,wifi_event,NULL));
    wifi_config_t conf={0};
    size_t n=strlen(CONFIG_TELEMETRY_WIFI_SSID), p=strlen(CONFIG_TELEMETRY_WIFI_PASSWORD);
    ESP_ERROR_CHECK(n && n<=sizeof conf.sta.ssid && p>=8 && p<sizeof conf.sta.password ? ESP_OK : ESP_ERR_INVALID_ARG);
    memcpy(conf.sta.ssid,CONFIG_TELEMETRY_WIFI_SSID,n);
    memcpy(conf.sta.password,CONFIG_TELEMETRY_WIFI_PASSWORD,p);
    conf.sta.threshold.authmode=WIFI_AUTH_WPA2_PSK;
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA,&conf));
    ESP_ERROR_CHECK(esp_wifi_start());
}
static int io_exact(int fd,uint8_t *buf,size_t len,bool send_data) {
    size_t got=0;
    int64_t deadline=esp_timer_get_time()+5000000;
    while(got<len) {
        if(esp_timer_get_time()>deadline||!(xEventGroupGetBits(events)&ONLINE)) return -1;
        int n=send_data?send(fd,buf+got,len-got,0):recv(fd,buf+got,len-got,0);
        if(n<=0) return -1;
        got+=n;
    }
    return 0;
}
static void dispatch(const uint8_t *payload,size_t len,uint32_t seq,uint8_t out[10]) {
    uint8_t op=payload[0],status=1;
    if((op==1||op==2)&&len==1) status=0;
    if(op==3&&len==2&&payload[1]<=1) {mode=payload[1];status=0;}
    wifi_ap_record_t ap={0}; int8_t rssi=-127;
    if(esp_wifi_sta_get_ap_info(&ap)==ESP_OK) rssi=ap.rssi;
    out[0]=status;out[1]=op;out[2]=mode;out[3]=(uint8_t)rssi;
    wire_store_be32(out+4,(uint32_t)(esp_timer_get_time()/1000));
    out[8]=seq>>8;out[9]=seq;
}
static void session(int fd,const uint8_t psk[32]) {
    uint8_t sh[ST_HELLO]="ST1S",ch[ST_HELLO],keys[64]={0};
    uint8_t head[ST_HEADER],body[ST_MAX+ST_TAG],plain[ST_MAX],frame[ST_HEADER+ST_MAX+ST_TAG];
    uint32_t last=0,seq; size_t len;
    struct timeval tv={.tv_sec=1,.tv_usec=0};
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&tv,sizeof tv);
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&tv,sizeof tv);
    if(!(xEventGroupGetBits(events)&ONLINE)) goto done;
    esp_fill_random(sh+4,ST_CHALLENGE);
    if(io_exact(fd,sh,sizeof sh,true)||io_exact(fd,ch,sizeof ch,false)||memcmp(ch,"ST1C",4)) goto done;
    if(st_keys(psk,sh+4,ch+4,keys)) goto done;
    while(last<ST_SESSION_LIMIT) {
        if(io_exact(fd,head,sizeof head,false)||st_header(head,ST_CMD,last,&seq,&len)) goto done;
        if(io_exact(fd,body,len+ST_TAG,false)||st_open(keys,head,body,len,body+len,plain)) goto done;
        last=seq; /* Only advance and dispatch after authentication. */
        uint8_t reply[10]; dispatch(plain,len,seq,reply);
        if(st_seal(keys+32,ST_RESPONSE,seq,reply,sizeof reply,frame)||
           io_exact(fd,frame,ST_HEADER+sizeof reply+ST_TAG,true)) goto done;
    }
done:
    mbedtls_platform_zeroize(keys,sizeof keys); mbedtls_platform_zeroize(plain,sizeof plain);
    ESP_LOGI(TAG,"Session closed; accepted frames=%lu",(unsigned long)last);
}
void app_main(void) {
    uint8_t psk[32]={0};
    if(st_selftest()) {ESP_LOGE(TAG,"Protocol self-test failed");return;}
    ESP_LOGI(TAG,"Protocol self-test passed");
    if(!load_psk(psk)||!strlen(CONFIG_TELEMETRY_WIFI_SSID)) {
        ESP_LOGW(TAG,"Provision Wi-Fi and a unique 32-byte PSK via menuconfig; refusing to listen");
        mbedtls_platform_zeroize(psk,sizeof psk);return;
    }
    esp_err_t ret=nvs_flash_init();
    if(ret==ESP_ERR_NVS_NO_FREE_PAGES||ret==ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());ret=nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);
    wifi_init();
    while(true) {
        xEventGroupWaitBits(events,ONLINE,pdFALSE,pdTRUE,portMAX_DELAY);
        int listener=socket(AF_INET,SOCK_STREAM,IPPROTO_TCP);
        if(listener<0){vTaskDelay(pdMS_TO_TICKS(1000));continue;}
        int yes=1;setsockopt(listener,SOL_SOCKET,SO_REUSEADDR,&yes,sizeof yes);
        struct sockaddr_in addr={.sin_family=AF_INET,.sin_port=htons(CONFIG_TELEMETRY_PORT),.sin_addr.s_addr=htonl(INADDR_ANY)};
        if(bind(listener,(struct sockaddr *)&addr,sizeof addr)||listen(listener,1)) {
            close(listener);vTaskDelay(pdMS_TO_TICKS(1000));continue;
        }
        while(xEventGroupGetBits(events)&ONLINE) {
            struct timeval timeout={.tv_sec=1}; fd_set readfds;FD_ZERO(&readfds);FD_SET(listener,&readfds);
            if(select(listener+1,&readfds,NULL,NULL,&timeout)<=0) continue;
            int fd=accept(listener,NULL,NULL);
            if(fd>=0){session(fd,psk);shutdown(fd,SHUT_RDWR);close(fd);}
        }
        close(listener);
    }
}

