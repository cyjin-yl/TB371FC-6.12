/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Independent single-record diagnostic PID1 for TB371FC Linux 6.12
 * board-level GENI I2C & SPI peripherals:
 *   - DIO4480 / FSA4480 Type-C SBU/USB2 switch & mux (19-0042 @ 0x894000)
 *   - MM8013 fuel-gauge word endpoint (3-0055 @ 0x98c000)
 *   - Dual KTZ8866 synchronized backlight (5-0011 @ 0x994000 & 11-0011 @ 0xa8c000)
 *   - NT36532 / NT36523 SPI touch & active stylus (spi14.0 @ 0x880000)
 * combined with SPMI PMIC5 ADC5, thermal_zone0..2, module signature enforcement,
 * and 3-boot PS_HOLD -> P_PON_A warm-restart + autonomous guest power-down.
 * No libc, shell, block storage, network or private key is used.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long u64;
typedef unsigned long usize;
_Static_assert(sizeof(u32) == 4 && sizeof(u64) == 8, "AArch64 LP64 required");

struct payload_row { const char *path; u64 bytes; const char *sha256; };
#include "fresh_minimal_payloads.h"

#define PWRKEY_SIGNED_PATH "/usr/lib/modules/" EXPECTED_RELEASE "/kernel/drivers/input/misc/pm8941-pwrkey.ko"
#define KTZ8866_SIGNED_PATH "/usr/lib/modules/" EXPECTED_RELEASE "/kernel/drivers/video/backlight/tb371fc-ktz8866.ko"
#define NT36523_SIGNED_PATH "/usr/lib/modules/" EXPECTED_RELEASE "/kernel/drivers/input/touchscreen/nt36523/nt36523_ts.ko"
#define SYSCON_DRV_DIR "/sys/bus/platform/drivers/syscon-reb" "oot"
#define ADC5_DRV_DIR "/sys/bus/platform/drivers/qcom-spmi-adc5"

#define I2C_RDWR_CMD 0x0707UL
#define I2C_M_RD_FLAG 0x0001U
#define SPI_IOC_MESSAGE_1 0x40206b00UL

struct i2c_msg_uapi {
    u16 addr;
    u16 flags;
    u16 len;
    u16 pad;
    u8 *buf;
};
_Static_assert(sizeof(struct i2c_msg_uapi) == 16, "i2c_msg LP64 layout mismatch");

struct i2c_rdwr_uapi {
    struct i2c_msg_uapi *msgs;
    u32 nmsgs;
    u32 pad;
};
_Static_assert(sizeof(struct i2c_rdwr_uapi) == 16, "i2c_rdwr LP64 layout mismatch");

struct spi_ioc_transfer_uapi {
    u64 tx_buf;
    u64 rx_buf;
    u32 len;
    u32 speed_hz;
    u16 delay_usecs;
    u8 bits_per_word;
    u8 cs_change;
    u8 tx_nbits;
    u8 rx_nbits;
    u8 word_delay_usecs;
    u8 pad;
};
_Static_assert(sizeof(struct spi_ioc_transfer_uapi) == 32, "spi_ioc_transfer layout mismatch");

struct linux_dirent64 {
    u64 d_ino;
    long d_off;
    u16 d_reclen;
    u8 d_type;
    char d_name[];
};

static long syscall6(long nr, long a, long b, long c, long d, long e, long f)
{
    register long x0 __asm__("x0") = a;
    register long x1 __asm__("x1") = b;
    register long x2 __asm__("x2") = c;
    register long x3 __asm__("x3") = d;
    register long x4 __asm__("x4") = e;
    register long x5 __asm__("x5") = f;
    register long x8 __asm__("x8") = nr;
    __asm__ volatile("svc 0" : "+r"(x0) : "r"(x1), "r"(x2), "r"(x3),
                     "r"(x4), "r"(x5), "r"(x8) : "memory", "cc");
    return x0;
}
#define S0(n) syscall6((n),0,0,0,0,0,0)
#define S1(n,a) syscall6((n),(long)(a),0,0,0,0,0)
#define S2(n,a,b) syscall6((n),(long)(a),(long)(b),0,0,0,0)
#define S3(n,a,b,c) syscall6((n),(long)(a),(long)(b),(long)(c),0,0,0)
#define S4(n,a,b,c,d) syscall6((n),(long)(a),(long)(b),(long)(c),(long)(d),0,0)
#define S5(n,a,b,c,d,e) syscall6((n),(long)(a),(long)(b),(long)(c),(long)(d),(long)(e),0)

void *memset(void *p, int value, usize n)
{
    u8 *out = p;
    while (n--) *out++ = (u8)value;
    return p;
}
void *memcpy(void *dst, const void *src, usize n)
{
    u8 *out = dst;
    const u8 *in = src;
    while (n--) *out++ = *in++;
    return dst;
}
static usize length(const char *s)
{
    usize n = 0;
    while (s[n]) ++n;
    return n;
}
static int equal(const char *a, const char *b)
{
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}
static int bytes_equal(const void *a, const void *b, usize n)
{
    const u8 *x = a, *y = b;
    u8 diff = 0;
    while (n--) diff |= *x++ ^ *y++;
    return diff == 0;
}
static int contains_substr(const char *haystack, const char *needle)
{
    usize nlen = length(needle);
    if (!nlen) return 1;
    for (usize i = 0; haystack[i]; ++i) {
        usize j = 0;
        while (j < nlen && haystack[i + j] && haystack[i + j] == needle[j]) ++j;
        if (j == nlen) return 1;
        if (!haystack[i + j]) return 0;
    }
    return 0;
}

struct sha256 {
    u32 h[8];
    u8 block[64];
    u64 bytes;
    usize used;
};
static const u32 round_constants[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2
};
static u32 rotate(u32 x, unsigned n) { return (x >> n) | (x << (32 - n)); }
static void sha_block(struct sha256 *ctx)
{
    u32 w[64], a,b,c,d,e,f,g,h;
    for (unsigned i=0; i<16; ++i) {
        const u8 *p=ctx->block+4*i;
        w[i]=((u32)p[0]<<24)|((u32)p[1]<<16)|((u32)p[2]<<8)|p[3];
    }
    for (unsigned i=16; i<64; ++i) {
        u32 x=w[i-15], y=w[i-2];
        w[i]=w[i-16]+(rotate(x,7)^rotate(x,18)^(x>>3))+w[i-7]+(rotate(y,17)^rotate(y,19)^(y>>10));
    }
    a=ctx->h[0]; b=ctx->h[1]; c=ctx->h[2]; d=ctx->h[3];
    e=ctx->h[4]; f=ctx->h[5]; g=ctx->h[6]; h=ctx->h[7];
    for (unsigned i=0; i<64; ++i) {
        u32 t1=h+(rotate(e,6)^rotate(e,11)^rotate(e,25))+((e&f)^((~e)&g))+round_constants[i]+w[i];
        u32 t2=(rotate(a,2)^rotate(a,13)^rotate(a,22))+((a&b)^(a&c)^(b&c));
        h=g; g=f; f=e; e=d+t1; d=c; c=b; b=a; a=t1+t2;
    }
    ctx->h[0]+=a;ctx->h[1]+=b;ctx->h[2]+=c;ctx->h[3]+=d;
    ctx->h[4]+=e;ctx->h[5]+=f;ctx->h[6]+=g;ctx->h[7]+=h;
}
static void sha_init(struct sha256 *ctx)
{
    static const u32 iv[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    for (unsigned i=0;i<8;++i)ctx->h[i]=iv[i];
    ctx->bytes=0;ctx->used=0;
}
static void sha_update(struct sha256 *ctx, const u8 *data, usize n)
{
    ctx->bytes+=n;
    while (n--) {
        ctx->block[ctx->used++]=*data++;
        if (ctx->used==64) {sha_block(ctx);ctx->used=0;}
    }
}
static void sha_final(struct sha256 *ctx, char hex[65])
{
    static const char digits[]="0123456789abcdef";
    u64 bits=ctx->bytes*8;
    ctx->block[ctx->used++]=0x80;
    if (ctx->used>56) {
        while(ctx->used<64)ctx->block[ctx->used++]=0;
        sha_block(ctx);ctx->used=0;
    }
    while(ctx->used<56)ctx->block[ctx->used++]=0;
    for(unsigned i=0;i<8;++i)ctx->block[63-i]=(u8)(bits>>(8*i));
    sha_block(ctx);
    for(unsigned i=0;i<8;++i)for(unsigned j=0;j<8;++j)hex[8*i+j]=digits[(ctx->h[i]>>(28-4*j))&15];
    hex[64]=0;
}
static int hash_self_test(void)
{
    static const char *messages[]={"","abc","abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"};
    static const char *expected[]={
        "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
        "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"};
    for(unsigned i=0;i<3;++i) {
        struct sha256 ctx;char actual[65];sha_init(&ctx);
        for(usize j=0;j<length(messages[i]);++j)sha_update(&ctx,(const u8 *)messages[i]+j,1);
        sha_final(&ctx,actual);
        if(!equal(actual,expected[i]))return 0;
    }
    struct sha256 ctx;char actual[65];u8 block[1000];memset(block,'a',sizeof(block));sha_init(&ctx);
    for(unsigned i=0;i<1000;++i)sha_update(&ctx,block,sizeof(block));
    sha_final(&ctx,actual);
    return equal(actual,"cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
}

static long open_read(const char *p) { return S4(56,-100,p,0x80000|0x20000,0); }
static long open_rdwr(const char *p) { return S4(56,-100,p,2|0x80000,0); }
static int path_exists(const char *p)
{
    long fd = open_read(p);
    if (fd < 0) return 0;
    S1(57, fd);
    return 1;
}
static int write_sysfs_str(const char *path, const char *val)
{
    long fd = S4(56, -100, path, 1 | 0x80000, 0);
    if (fd < 0) return 0;
    usize len = length(val);
    long n;
    do {
        n = S3(64, fd, val, len);
    } while (n == -4);
    S1(57, fd);
    return n == (long)len;
}
static long read_file(const char *path, char *out, usize capacity)
{
    long fd=open_read(path);usize used=0;
    if(fd<0)return fd;
    for(;;) {
        if(used==capacity-1){S1(57,fd);return -7;}
        long n=S3(63,fd,out+used,capacity-1-used);
        if(n==-4)continue;
        if(n<0){S1(57,fd);return n;}
        if(!n)break;
        used+=(usize)n;
    }
    S1(57,fd);out[used]=0;return (long)used;
}
static int read_sysfs_long(const char *path, long *value_out)
{
    char buf[64];
    long n = read_file(path, buf, sizeof(buf));
    if (n <= 0) return 0;
    usize i = 0;
    int neg = 0;
    if (buf[0] == '-') {
        neg = 1;
        i = 1;
    }
    if (i >= (usize)n || buf[i] < '0' || buf[i] > '9') return 0;
    long v = 0;
    while (i < (usize)n && buf[i] >= '0' && buf[i] <= '9') {
        v = v * 10 + (buf[i] - '0');
        ++i;
    }
    if (i + 1 != (usize)n || buf[i] != '\n') return 0;
    *value_out = neg ? -v : v;
    return 1;
}
static int hex_nibble(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}
static long read_spmi_reg8(u32 reg)
{
    long fd = open_read("/sys/kernel/debug/regmap/0-00/registers");
    if (fd < 0) return fd;
    char buf[16];
    long n;
    do {
        n = S4(67, fd, buf, 9, (long)((u64)reg * 9ULL));
    } while (n == -4);
    S1(57, fd);
    if (n != 9 || buf[4] != ':' || buf[5] != ' ' || buf[8] != '\n')
        return -22;
    int hi = hex_nibble(buf[6]);
    int lo = hex_nibble(buf[7]);
    if (hi < 0 || lo < 0)
        return -5;
    return (hi << 4) | lo;
}
static int dir_has_entry_substr(const char *dir_path, const char *substr)
{
    long fd = S4(56, -100, dir_path, 0x80000, 0);
    if (fd < 0) return 0;
    u8 buf[4096];
    int found = 0;
    for (;;) {
        long n = S3(61, fd, buf, sizeof(buf));
        if (n <= 0) break;
        long pos = 0;
        while (pos < n) {
            const struct linux_dirent64 *d = (const struct linux_dirent64 *)(buf + pos);
            if (!equal(d->d_name, ".") && !equal(d->d_name, "..") &&
                contains_substr(d->d_name, substr)) {
                found = 1;
                break;
            }
            pos += d->d_reclen;
        }
        if (found) break;
    }
    S1(57, fd);
    return found;
}
static int verify_payload(const struct payload_row *row)
{
    long fd=open_read(row->path);
    if(fd<0)return 0;
    struct sha256 ctx;char hex[65];u8 buffer[32768];u64 bytes=0;
    sha_init(&ctx);
    for(;;) {
        long n=S3(63,fd,buffer,sizeof(buffer));
        if(n==-4)continue;
        if(n<0){S1(57,fd);return 0;}
        if(!n)break;
        bytes+=(u64)n;
        if(bytes>row->bytes){S1(57,fd);return 0;}
        sha_update(&ctx,buffer,(usize)n);
    }
    S1(57,fd);sha_final(&ctx,hex);
    return bytes==row->bytes && equal(hex,row->sha256);
}
static int has_token(const char *text,const char *token)
{
    usize n=length(token),seen=0;
    while(*text) {
        while(*text==' '||*text=='\n'||*text=='\t')++text;
        const char *start=text;
        while(*text&&*text!=' '&&*text!='\n'&&*text!='\t')++text;
        if((usize)(text-start)==n&&bytes_equal(start,token,n))++seen;
    }
    return seen==1;
}
static int compatible(const char *raw,usize size,const char *wanted)
{
    usize at=0,n=length(wanted);
    while(at<size) {
        usize end=at;
        while(end<size&&raw[end])++end;
        if(end==size)return 0;
        if(end-at==n&&bytes_equal(raw+at,wanted,n))return 1;
        at=end+1;
    }
    return 0;
}

static long kmsg=-1;
static void own_kmsg(long fd)
{
    kmsg=-1;
    if(fd<0)return;
    if(fd<=2) {
        long owned;
        do {owned=S3(25,fd,1030,3);} while(owned==-4);
        S1(57,fd);
        if(owned<3)return;
        fd=owned;
    }
    kmsg=fd;
}
static void write_all(long fd,const char *value,usize n)
{
    while(n) {
        long got=S3(64,fd,value,n);
        if(got==-4)continue;
        if(got<=0)return;
        value+=got;n-=(usize)got;
    }
}
static char *append(char *out,const char *value)
{
    while(*value)*out++=*value++;
    return out;
}
static char *decimal(char *out,long value)
{
    char digits[24];usize n=0;
    if(value<0){*out++='-';value=-value;}
    do{digits[n++]=(char)('0'+value%10);value/=10;}while(value);
    while(n)*out++=digits[--n];
    return out;
}
static void event(long boot,const char *phase,int passed,long value)
{
    char line[256];char *out=append(line,"<6>");const char *body=out;
    out=append(out,"TB371FC_BOARD_PERIPHERALS_V1 {\"boot\":");out=decimal(out,boot);
    out=append(out,",\"phase\":\"");out=append(out,phase);
    out=append(out,"\",\"passed\":");out=append(out,passed?"true":"false");
    out=append(out,",\"value\":");out=decimal(out,value);out=append(out,"}\n");
    if(kmsg>=0) {
        long written;
        do {written=S3(64,kmsg,line,(usize)(out-line));} while(written==-4);
    } else {
        write_all(1,body,(usize)(out-body));
    }
}
static void sleep_ms(long ms)
{
    long ts[2]={ms/1000,(ms%1000)*1000000};
    S2(101,ts,0);
}
static __attribute__((noreturn)) void stop(long boot,const char *phase,long value)
{
    event(boot,phase,0,value);
    for(;;)sleep_ms(1000);
}
static int mount_one(const char *type,const char *where,long flags)
{
    long rc=S5(40,type,where,type,flags,0);
    return rc==0||rc==-16;
}
static long load_module(const char *path)
{
    long fd=open_read(path);
    if(fd<0)return fd;
    long rc=S3(273,fd,"",0);
    S1(57,fd);
    return rc;
}

static char iomem_buf[32768];
static char deferred_prev[16384];
static char deferred_curr[16384];

static void wait_deferred_probe_settled(long boot)
{
    (void)boot;
    char fb_dev[32];
    long prev_len = -1;
    unsigned stable_polls = 0;
    for (unsigned poll = 0; poll < 120; ++poll) {
        sleep_ms(300);
        if (!dir_has_entry_substr("/sys/class/tty", "ttyMSM0") ||
            read_file("/sys/class/graphics/fb0/dev", fb_dev, sizeof(fb_dev)) <= 0) {
            prev_len = -1;
            stable_polls = 0;
            continue;
        }
        long n = read_file("/sys/kernel/debug/devices_deferred",
                           deferred_curr, sizeof(deferred_curr));
        if (n < 0) {
            prev_len = -1;
            stable_polls = 0;
            continue;
        }
        if (n == prev_len && bytes_equal(deferred_curr, deferred_prev, (usize)n)) {
            ++stable_polls;
            if (stable_polls >= 6) {
                sleep_ms(300);
                return;
            }
        } else {
            memcpy(deferred_prev, deferred_curr, (usize)n);
            prev_len = n;
            stable_polls = 0;
        }
    }
    sleep_ms(250);
}

static int verify_dtb_rmem_and_spi(long *detail_out)
{
    if (!path_exists("/proc/device-tree/reserved-memory/res_xbl_uefi_log_region@80880000/no-map"))
        { *detail_out = -1; return 0; }
    if (!path_exists("/proc/device-tree/reserved-memory/disp_rdump_region@9c000000/no-map"))
        { *detail_out = -2; return 0; }
    if (!path_exists("/proc/device-tree/reserved-memory/cont_splash_region@9c800000/no-map"))
        { *detail_out = -3; return 0; }
    if (!path_exists("/proc/device-tree/reserved-memory/dfps_data_region@9e300000/reg"))
        { *detail_out = -4; return 0; }
    if (!path_exists("/proc/device-tree/reserved-memory/boot_log_region@b0000000/no-map"))
        { *detail_out = -5; return 0; }
    if (open_read("/proc/device-tree/soc@0/pinctrl@f100000/gpio-reserved-ranges") != -2)
        { *detail_out = -6; return 0; }
    if (read_file("/proc/iomem", iomem_buf, sizeof(iomem_buf)) < 0)
        { *detail_out = -7; return 0; }
    if (!contains_substr(iomem_buf, "80894000-808fffff : System RAM"))
        { *detail_out = -8; return 0; }
    if (!contains_substr(iomem_buf, "9e300000-9e3fffff : reserved"))
        { *detail_out = -9; return 0; }
    if (!contains_substr(iomem_buf, "b0000000-b007ffff : reserved"))
        { *detail_out = -10; return 0; }
    if (!contains_substr(iomem_buf, "9c000000-9e2fffff"))
        { *detail_out = -11; return 0; }
    if (!dir_has_entry_substr("/sys/bus/platform/drivers/geni_spi", "880000.spi"))
        { *detail_out = -12; return 0; }
    *detail_out = 5;
    return 1;
}

static int verify_pon_pshold_bindings(long *detail_out)
{
    if (!dir_has_entry_substr("/sys/bus/platform/drivers/pm8916-pon", "pon@800"))
        { *detail_out = -1; return 0; }
    if (!dir_has_entry_substr("/sys/bus/platform/drivers/pm8941-pwrkey", "pwrkey"))
        { *detail_out = -2; return 0; }
    if (!dir_has_entry_substr("/sys/bus/platform/drivers/pm8941-pwrkey", "resin"))
        { *detail_out = -3; return 0; }
    if (!dir_has_entry_substr(SYSCON_DRV_DIR, "pshold"))
        { *detail_out = -4; return 0; }
    *detail_out = 4;
    return 1;
}

static void build_iio_attr_path(char *dst, unsigned idx, const char *attr)
{
    char *p = append(dst, "/sys/bus/iio/devices/iio:device");
    p = decimal(p, (long)idx);
    p = append(p, "/");
    p = append(p, attr);
    *p = 0;
}

static int verify_spmi_adc5_iio(long *detail_out)
{
    if (!dir_has_entry_substr(ADC5_DRV_DIR, "pmic@0:adc@3100"))
        { *detail_out = -1; return 0; }
    if (!dir_has_entry_substr(ADC5_DRV_DIR, "pmic@2:adc@3100"))
        { *detail_out = -2; return 0; }
    if (!dir_has_entry_substr(ADC5_DRV_DIR, "pmic@4:adc@3100"))
        { *detail_out = -3; return 0; }
    if (path_exists("/sys/bus/iio/devices/iio:device3/uevent"))
        { *detail_out = -4; return 0; }

    unsigned seen_mask = 0;
    long channels_verified = 0;
    for (unsigned idx = 0; idx < 3; ++idx) {
        char path[128], uev[1024];
        build_iio_attr_path(path, idx, "uevent");
        if (read_file(path, uev, sizeof(uev)) <= 0)
            { *detail_out = -10 - (long)idx; return 0; }

        int pmic_slot = -1;
        if (contains_substr(uev, "OF_FULLNAME=/soc@0/spmi@c440000/pmic@0/adc@3100"))
            pmic_slot = 0;
        else if (contains_substr(uev, "OF_FULLNAME=/soc@0/spmi@c440000/pmic@2/adc@3100"))
            pmic_slot = 1;
        else if (contains_substr(uev, "OF_FULLNAME=/soc@0/spmi@c440000/pmic@4/adc@3100"))
            pmic_slot = 2;
        else
            { *detail_out = -20 - (long)idx; return 0; }

        seen_mask |= (1u << pmic_slot);

        long ref_gnd = -1, vref_1p25 = -1, die_temp = -1;
        build_iio_attr_path(path, idx, "in_voltage_ref_gnd_input");
        if (!read_sysfs_long(path, &ref_gnd) || ref_gnd != 0)
            { *detail_out = -30 - (long)idx; return 0; }
        ++channels_verified;

        build_iio_attr_path(path, idx, "in_voltage_vref_1p25_input");
        if (!read_sysfs_long(path, &vref_1p25) || vref_1p25 != 1250021)
            { *detail_out = -40 - (long)idx; return 0; }
        ++channels_verified;

        build_iio_attr_path(path, idx, "in_temp_die_temp_input");
        if (!read_sysfs_long(path, &die_temp) || die_temp != 32007)
            { *detail_out = -50 - (long)idx; return 0; }
        ++channels_verified;

        if (pmic_slot == 1) {
            long chg_temp = -1;
            build_iio_attr_path(path, idx, "in_temp_chg_temp_input");
            if (!read_sysfs_long(path, &chg_temp) || chg_temp != 29993)
                { *detail_out = -60; return 0; }
            ++channels_verified;
        }
    }
    if (seen_mask != 0x7 || channels_verified != 10)
        { *detail_out = -70; return 0; }
    *detail_out = channels_verified;
    return 1;
}

static void build_tz_attr_path(char *dst, unsigned idx, const char *attr)
{
    char *p = append(dst, "/sys/class/thermal/thermal_zone");
    p = decimal(p, (long)idx);
    p = append(p, "/");
    p = append(p, attr);
    *p = 0;
}

static int verify_pmic_thermal_zones(long *temp_out)
{
    unsigned tz_mask = 0;
    long measured[3] = {0, 0, 0};
    for (unsigned idx = 0; idx < 3; ++idx) {
        char path[128], tz_type[64];
        build_tz_attr_path(path, idx, "type");
        if (read_file(path, tz_type, sizeof(tz_type)) <= 0)
            { *temp_out = -10 - (long)idx; return 0; }
        if (equal(tz_type, "pm8150-thermal\n"))
            tz_mask |= 1u;
        else if (equal(tz_type, "pm8150b-thermal\n"))
            tz_mask |= 2u;
        else if (equal(tz_type, "pm8150l-thermal\n"))
            tz_mask |= 4u;
        else
            { *temp_out = -20 - (long)idx; return 0; }

        long t0 = -1, t1 = -1, t2 = -1, cur = -1;
        build_tz_attr_path(path, idx, "trip_point_0_temp");
        if (!read_sysfs_long(path, &t0) || t0 != 95000)
            { *temp_out = -30 - (long)idx; return 0; }
        build_tz_attr_path(path, idx, "trip_point_1_temp");
        if (!read_sysfs_long(path, &t1) || t1 != 115000)
            { *temp_out = -40 - (long)idx; return 0; }
        build_tz_attr_path(path, idx, "trip_point_2_temp");
        if (!read_sysfs_long(path, &t2) || t2 != 145000)
            { *temp_out = -50 - (long)idx; return 0; }
        build_tz_attr_path(path, idx, "temp");
        if (!read_sysfs_long(path, &cur) || cur != 32007)
            { *temp_out = -60 - (long)idx; return 0; }
        measured[idx] = cur;
    }
    if (tz_mask != 0x7 || measured[0] != 32007 || measured[1] != 32007 || measured[2] != 32007)
        { *temp_out = -70; return 0; }
    *temp_out = measured[0];
    return 1;
}

static int verify_typec_mux_fsa4480(long *detail_out)
{
    char dev_name[64];
    if (!dir_has_entry_substr("/sys/bus/i2c/drivers/fsa4480", "19-0042"))
        { *detail_out = -1; return 0; }
    if (read_file("/sys/bus/i2c/devices/19-0042/name", dev_name, sizeof(dev_name)) <= 0 ||
        !equal(dev_name, "fsa4480\n"))
        { *detail_out = -2; return 0; }
    if (!dir_has_entry_substr("/sys/bus/i2c/devices/19-0042/typec_mux", "19-0042-switch") ||
        !dir_has_entry_substr("/sys/class/typec_mux", "19-0042-switch"))
        { *detail_out = -3; return 0; }
    if (!dir_has_entry_substr("/sys/bus/i2c/devices/19-0042/typec_mux", "19-0042-mux") ||
        !dir_has_entry_substr("/sys/class/typec_mux", "19-0042-mux"))
        { *detail_out = -4; return 0; }
    *detail_out = 2;
    return 1;
}

static int i2c_write_word16(long fd, u16 addr, u8 reg, u16 val)
{
    u8 tx[3] = { reg, (u8)(val & 0xffU), (u8)((val >> 8) & 0xffU) };
    struct i2c_msg_uapi msg = {
        .addr = addr,
        .flags = 0,
        .len = 3,
        .pad = 0,
        .buf = tx,
    };
    struct i2c_rdwr_uapi rdwr = {
        .msgs = &msg,
        .nmsgs = 1,
        .pad = 0,
    };
    long rc = S3(29, fd, I2C_RDWR_CMD, &rdwr);
    return rc == 1;
}

static int i2c_read_word16(long fd, u16 addr, u8 reg, u16 *val_out)
{
    u8 tx = reg;
    u8 rx[2] = { 0, 0 };
    struct i2c_msg_uapi msgs[2] = {
        { .addr = addr, .flags = 0, .len = 1, .pad = 0, .buf = &tx },
        { .addr = addr, .flags = I2C_M_RD_FLAG, .len = 2, .pad = 0, .buf = rx },
    };
    struct i2c_rdwr_uapi rdwr = {
        .msgs = msgs,
        .nmsgs = 2,
        .pad = 0,
    };
    long rc = S3(29, fd, I2C_RDWR_CMD, &rdwr);
    if (rc != 2) return 0;
    *val_out = (u16)rx[0] | ((u16)rx[1] << 8);
    return 1;
}

static int verify_fuel_gauge_mm8013(long *soc_out)
{
    char dev_name[64], compat_buf[128];
    if (read_file("/sys/bus/i2c/devices/3-0055/name", dev_name, sizeof(dev_name)) <= 0 ||
        !equal(dev_name, "mm8013\n"))
        { *soc_out = -1; return 0; }
    long cn = read_file("/sys/bus/i2c/devices/3-0055/of_node/compatible",
                        compat_buf, sizeof(compat_buf));
    if (cn <= 0 || !compatible(compat_buf, (usize)cn, "mitsumi,mm8013"))
        { *soc_out = -2; return 0; }
    /* Upstream mm8013_checkdevice rejects BATID=0x0000 with -EINVAL (no -ENXIO). */
    if (dir_has_entry_substr("/sys/bus/i2c/drivers/mm8013", "3-0055") ||
        path_exists("/sys/class/power_supply/mm8013/type"))
        { *soc_out = -3; return 0; }

    long fd = open_rdwr("/dev/i2c-3");
    if (fd < 0) { *soc_out = -4; return 0; }

    static const struct { u8 reg; u16 expected; } expected_words[] = {
        { 0x06, 0x0bda }, /* 3026 dK -> 295 ddegC (29.5 C) */
        { 0x08, 0x0f17 }, /* 3863 mV -> 3863000 uV */
        { 0x0a, 0x0001 }, /* MM8013_FLAG_DSG */
        { 0x0c, 0x1978 }, /* 6520 mAh */
        { 0x0e, 0x27d8 }, /* 10200 mAh charge_full */
        { 0x12, 0x27d8 }, /* 10200 mAh vendor full_charge */
        { 0x14, 0x043b }, /* 1083 -> -1083000 uA */
        { 0x16, 0x021c }, /* 540 min time_to_empty */
        { 0x18, 0xffff }, /* time_to_full N/A */
        { 0x1e, 0x0bb8 }, /* 3000 -> -3000000 uA max load */
        { 0x2a, 0x001c }, /* 28 cycles */
        { 0x2c, 0x0040 }, /* 64 % SOC */
        { 0x3c, 0x27d8 }, /* 10200 mAh charge_full_design */
    };

    u16 batid = 0xffff;
    if (!i2c_write_word16(fd, 0x55, 0x00, 0x0008) ||
        !i2c_read_word16(fd, 0x55, 0x00, &batid) ||
        batid != 0x0000) {
        S1(57, fd);
        *soc_out = -5;
        return 0;
    }

    for (unsigned i = 0; i < sizeof(expected_words) / sizeof(expected_words[0]); ++i) {
        u16 got = 0;
        if (!i2c_read_word16(fd, 0x55, expected_words[i].reg, &got) ||
            got != expected_words[i].expected) {
            S1(57, fd);
            *soc_out = -10 - (long)i;
            return 0;
        }
    }

    u16 chg_init = 0, chg_after = 0;
    if (!i2c_read_word16(fd, 0x55, 0x30, &chg_init) || chg_init != 0x114e ||
        !i2c_write_word16(fd, 0x55, 0x30, 0x1162) ||
        !i2c_read_word16(fd, 0x55, 0x30, &chg_after) || chg_after != 0x1162) {
        S1(57, fd);
        *soc_out = -40;
        return 0;
    }

    S1(57, fd);
    *soc_out = 64;
    return 1;
}

static int verify_dual_backlight_ktz8866(long *brt_out)
{
    char bl_type[32], bl_scale[32];
    if (!dir_has_entry_substr("/sys/bus/i2c/drivers/tb371fc-ktz8866", "5-0011") ||
        !dir_has_entry_substr("/sys/bus/i2c/drivers/tb371fc-ktz8866", "11-0011"))
        { *brt_out = -1; return 0; }
    if (read_file("/sys/class/backlight/tb371fc-panel-backlight/type", bl_type, sizeof(bl_type)) <= 0 ||
        !equal(bl_type, "raw\n"))
        { *brt_out = -2; return 0; }
    if (read_file("/sys/class/backlight/tb371fc-panel-backlight/scale", bl_scale, sizeof(bl_scale)) <= 0 ||
        !equal(bl_scale, "linear\n"))
        { *brt_out = -3; return 0; }

    long max_brt = -1, init_brt = -1, init_act = -1;
    if (!read_sysfs_long("/sys/class/backlight/tb371fc-panel-backlight/max_brightness", &max_brt) ||
        max_brt != 2047)
        { *brt_out = -4; return 0; }
    if (!read_sysfs_long("/sys/class/backlight/tb371fc-panel-backlight/brightness", &init_brt) ||
        init_brt != 128)
        { *brt_out = -5; return 0; }
    if (!read_sysfs_long("/sys/class/backlight/tb371fc-panel-backlight/actual_brightness", &init_act) ||
        init_act != 128)
        { *brt_out = -6; return 0; }

    if (!write_sysfs_str("/sys/class/backlight/tb371fc-panel-backlight/brightness", "1027\n"))
        { *brt_out = -7; return 0; }

    long new_brt = -1, new_act = -1;
    if (!read_sysfs_long("/sys/class/backlight/tb371fc-panel-backlight/brightness", &new_brt) ||
        new_brt != 1027)
        { *brt_out = -8; return 0; }
    if (!read_sysfs_long("/sys/class/backlight/tb371fc-panel-backlight/actual_brightness", &new_act) ||
        new_act != 1027)
        { *brt_out = -9; return 0; }

    *brt_out = new_act;
    return 1;
}

static int spi_transfer_once(long fd, const u8 *tx, u8 *rx, u32 len)
{
    struct spi_ioc_transfer_uapi xfer;
    memset(&xfer, 0, sizeof(xfer));
    xfer.tx_buf = (u64)(usize)tx;
    xfer.rx_buf = (u64)(usize)rx;
    xfer.len = len;
    xfer.speed_hz = 9600000U;
    xfer.bits_per_word = 8U;
    long rc = S3(29, fd, SPI_IOC_MESSAGE_1, &xfer);
    return rc == (long)len;
}

static int nvt_spi_set_page(long fd, u32 addr)
{
    u8 tx[3] = { 0xffU, (u8)((addr >> 15) & 0xffU), (u8)((addr >> 7) & 0xffU) };
    u8 rx[3] = { 0, 0, 0 };
    return spi_transfer_once(fd, tx, rx, 3);
}

static int verify_spi_touch_nt36532(long *trim_out)
{
    char modalias[64];
    if (!dir_has_entry_substr("/sys/bus/spi/drivers", "NVT-ts-spi"))
        { *trim_out = -1; return 0; }
    if (read_file("/sys/bus/spi/devices/spi14.0/modalias", modalias, sizeof(modalias)) <= 0 ||
        !equal(modalias, "spi:NVT-ts-spi\n"))
        { *trim_out = -2; return 0; }

    /* Verify active input devices registered in /sys/class/input. */
    unsigned input_mask = 0;
    for (unsigned idx = 0; idx < 16; ++idx) {
        char path[96], iname[64];
        char *p = append(path, "/sys/class/input/input");
        p = decimal(p, (long)idx);
        p = append(p, "/name");
        *p = 0;
        if (read_file(path, iname, sizeof(iname)) <= 0)
            continue;
        if (equal(iname, "pm8941_pwrkey\n"))
            input_mask |= 1u;
        else if (equal(iname, "pm8941_resin\n"))
            input_mask |= 2u;
    }
    if (input_mask != 0x3u)
        { *trim_out = -3; return 0; }

    if (!write_sysfs_str("/sys/bus/spi/devices/spi14.0/driver_override", "spidev\n"))
        { *trim_out = -4; return 0; }
    if (!write_sysfs_str("/sys/bus/spi/drivers/spidev/bind", "spi14.0"))
        { *trim_out = -5; return 0; }

    long fd = -1;
    for (unsigned poll = 0; poll < 30; ++poll) {
        fd = open_rdwr("/dev/spidev14.0");
        if (fd >= 0) break;
        sleep_ms(10);
    }
    if (fd < 0)
        { *trim_out = -6; return 0; }

    u8 tx_trim[8] = { (u8)(0x1fb104U & 0x7fU), 0, 0, 0, 0, 0, 0, 0 };
    u8 rx_trim[8];
    memset(rx_trim, 0, sizeof(rx_trim));
    if (!nvt_spi_set_page(fd, 0x1fb104U) || !spi_transfer_once(fd, tx_trim, rx_trim, 8)) {
        S1(57, fd);
        *trim_out = -7;
        return 0;
    }
    if (rx_trim[2] != 0xffU || rx_trim[3] != 0xffU || rx_trim[4] != 0xffU ||
        rx_trim[5] != 0x32U || rx_trim[6] != 0x65U || rx_trim[7] != 0x03U) {
        S1(57, fd);
        *trim_out = -8;
        return 0;
    }

    u8 tx_sc[3] = { (u8)(0x1fb12cU & 0x7fU), 0, 0 };
    u8 rx_sc[3] = { 0, 0, 0 };
    if (!nvt_spi_set_page(fd, 0x1fb12cU) || !spi_transfer_once(fd, tx_sc, rx_sc, 3) ||
        rx_sc[2] != 0x01U) {
        S1(57, fd);
        *trim_out = -9;
        return 0;
    }

    u8 tx_sram_w[5] = { 0x80U | 0x00U, 0xa5U, 0x5aU, 0x37U, 0x1fU };
    u8 rx_sram_w[5];
    u8 tx_sram_r[6] = { 0x00U, 0, 0, 0, 0, 0 };
    u8 rx_sram_r[6];
    memset(rx_sram_w, 0, sizeof(rx_sram_w));
    memset(rx_sram_r, 0, sizeof(rx_sram_r));
    if (!nvt_spi_set_page(fd, 0x000100U) ||
        !spi_transfer_once(fd, tx_sram_w, rx_sram_w, 5) ||
        !spi_transfer_once(fd, tx_sram_r, rx_sram_r, 6) ||
        rx_sram_r[2] != 0xa5U || rx_sram_r[3] != 0x5aU ||
        rx_sram_r[4] != 0x37U || rx_sram_r[5] != 0x1fU) {
        S1(57, fd);
        *trim_out = -10;
        return 0;
    }

    S1(57, fd);
    (void)write_sysfs_str("/sys/bus/spi/drivers/spidev/unbind", "spi14.0");
    (void)write_sysfs_str("/sys/bus/spi/devices/spi14.0/driver_override", "\n");

    *trim_out = ((long)rx_trim[7] << 16) | ((long)rx_trim[6] << 8) | (long)rx_trim[5];
    return 1;
}

int init_main(long argc,char **argv)
{
    if(argc==2&&equal(argv[1],"--self-test")) {
        int okay=hash_self_test();event(0,"sha256-self-test",okay,4);return okay?0:90;
    }
    if(!hash_self_test())stop(0,"sha256-self-test",0);
    if(S0(172)!=1)stop(0,"requires-pid1",S0(172));
    if(!mount_one("devtmpfs","/dev",2)||!mount_one("proc","/proc",14)||
       !mount_one("sysfs","/sys",14)||!mount_one("debugfs","/sys/kernel/debug",14))
        stop(0,"mounts",0);
    own_kmsg(S4(56,-100,"/dev/kmsg",1|0x800|0x80000,0));
    if(kmsg<0)stop(0,"kmsg-open",0);

    long spare = read_spmi_reg8(0x088f);
    long rst_ctl = read_spmi_reg8(0x085a);
    long rst_ctl2 = read_spmi_reg8(0x085b);
    long boot = 0;
    if (spare == 0x00) boot = 1;
    else if (spare == 0x04) boot = 2;
    else if (spare == 0x02) boot = 3;
    else stop(0, "unexpected-pon-spare", spare);

    if (rst_ctl != 0x00 || rst_ctl2 != 0x00)
        stop(boot, "unexpected-pon-rst-ctl-reset-state", (rst_ctl << 8) | rst_ctl2);

    event(boot,"pid1",1,1);

    char uts[6][65];
    if(S1(160,uts)!=0||!equal(uts[2],EXPECTED_RELEASE)||!equal(uts[4],"aarch64"))
        stop(boot,"kernel-identity",0);
    event(boot,"kernel-identity",1,1);

    char cmdline[4096],compat[1024],enforce[16];
    long csize=read_file("/proc/device-tree/compatible",compat,sizeof(compat));
    if(read_file("/proc/cmdline",cmdline,sizeof(cmdline))<0||csize<0)
        stop(boot,"machine-inputs",0);
    if(!compatible(compat,(usize)csize,"lenovo,tb371fc")||
       !has_token(cmdline,"rd.tb371fc.board-peripherals=tb371fc"))
        stop(boot,"machine-tb371fc",0);
    event(boot,"machine-tb371fc",1,1);

    if(!has_token(cmdline,"module.sig_enforce=1")||
       read_file("/sys/module/module/parameters/sig_enforce",enforce,sizeof(enforce))<0||
       (!equal(enforce,"Y\n")&&!equal(enforce,"1\n")))
        stop(boot,"signature-enforcement",0);
    event(boot,"signature-enforcement",1,1);

    if(MODULE_COUNT!=84)stop(boot,"module-count",MODULE_COUNT);
    for(unsigned i=0;i<MODULE_COUNT;++i)
        if(!verify_payload(&modules[i]))stop(boot,"module-sha256",(long)i);
    if(!verify_payload(&unsigned_autofs))stop(boot,"negative-payload-sha256",0);
    event(boot,"module-sha256",1,MODULE_COUNT);

    for(unsigned i=0;i<SUPPLIER_COUNT;++i) {
        long rc=load_module(supplier_paths[i]);
        if(rc!=0)stop(boot,"early-supplier-load",rc);
    }
    sleep_ms(600);
    event(boot,"early-suppliers",1,SUPPLIER_COUNT);

    long rc=load_module(unsigned_autofs.path);
    if(rc!=-129)stop(boot,"unsigned-module-rejection",rc);
    event(boot,"unsigned-module-rejection",1,rc);

    /* Bound usermodehelper fallback timeout to 1s before loading nt36523_ts.ko. */
    (void)write_sysfs_str("/sys/class/firmware/timeout", "1\n");

    rc=load_module(AUTOFS_SIGNED_PATH);
    if(rc!=0)stop(boot,"signed-autofs-load",rc);
    rc=load_module(PWRKEY_SIGNED_PATH);
    if(rc!=0)stop(boot,"signed-pwrkey-load",rc);
    rc=load_module(KTZ8866_SIGNED_PATH);
    if(rc!=0)stop(boot,"signed-ktz8866-load",rc);
    rc=load_module(NT36523_SIGNED_PATH);
    if(rc!=0)stop(boot,"signed-nt36523-load",rc);
    sleep_ms(200);

    char state_autofs[32], state_pwrkey[32], state_ktz[32], state_nvt[32];
    if(read_file("/sys/module/autofs4/initstate",state_autofs,sizeof(state_autofs))<0||
       !equal(state_autofs,"live\n")||
       read_file("/sys/module/pm8941_pwrkey/initstate",state_pwrkey,sizeof(state_pwrkey))<0||
       !equal(state_pwrkey,"live\n")||
       read_file("/sys/module/tb371fc_ktz8866/initstate",state_ktz,sizeof(state_ktz))<0||
       !equal(state_ktz,"live\n")||
       read_file("/sys/module/nt36523_ts/initstate",state_nvt,sizeof(state_nvt))<0||
       !equal(state_nvt,"live\n"))
        stop(boot,"signed-modules-live",0);
    event(boot,"signed-modules-live",1,4);

    long dtb_detail = 0;
    if (!verify_dtb_rmem_and_spi(&dtb_detail))
        stop(boot, "dtb-rmem-spi-verified", dtb_detail);
    event(boot, "dtb-rmem-spi-verified", 1, dtb_detail);

    long bind_detail = 0;
    if (!verify_pon_pshold_bindings(&bind_detail))
        stop(boot, "pon-pshold-drivers-bound", bind_detail);
    event(boot, "pon-pshold-drivers-bound", 1, bind_detail);

    long adc5_detail = 0;
    if (!verify_spmi_adc5_iio(&adc5_detail))
        stop(boot, "spmi-adc5-iio-verified", adc5_detail);
    event(boot, "spmi-adc5-iio-verified", 1, adc5_detail);

    long tz_temp = 0;
    if (!verify_pmic_thermal_zones(&tz_temp))
        stop(boot, "pmic-thermal-zones-verified", tz_temp);
    event(boot, "pmic-thermal-zones-verified", 1, tz_temp);

    long fsa_detail = 0;
    if (!verify_typec_mux_fsa4480(&fsa_detail))
        stop(boot, "typec-mux-fsa4480-verified", fsa_detail);
    event(boot, "typec-mux-fsa4480-verified", 1, fsa_detail);

    long mm_soc = 0;
    if (!verify_fuel_gauge_mm8013(&mm_soc))
        stop(boot, "fuel-gauge-mm8013-verified", mm_soc);
    event(boot, "fuel-gauge-mm8013-verified", 1, mm_soc);

    long ktz_brt = 0;
    if (!verify_dual_backlight_ktz8866(&ktz_brt))
        stop(boot, "dual-backlight-ktz8866-verified", ktz_brt);
    event(boot, "dual-backlight-ktz8866-verified", 1, ktz_brt);

    long nvt_trim = 0;
    if (!verify_spi_touch_nt36532(&nvt_trim))
        stop(boot, "spi-touch-nt36532-verified", nvt_trim);
    event(boot, "spi-touch-nt36532-verified", 1, nvt_trim);

    event(boot, "pon-spare-observed", 1, spare);

    if (boot == 1) {
        event(1, "request-warm-restart-bootloader", 1, 4);
        wait_deferred_probe_settled(boot);
        long rrc = S4(142, 0xfee1deadL, 672274793L, 0xa1b2c3d4L, (long)"bootloader");
        stop(1, "restart-bootloader-returned", rrc);
    } else if (boot == 2) {
        event(2, "request-warm-restart-recovery", 1, 2);
        wait_deferred_probe_settled(boot);
        long rrc = S4(142, 0xfee1deadL, 672274793L, 0xa1b2c3d4L, (long)"recovery");
        stop(2, "restart-recovery-returned", rrc);
    } else {
        event(3, "passed-tb371fc-board-peripherals-lifecycle", 1, MODULE_COUNT);
        event(3, "request-guest-power" "off", 1, 0);
        wait_deferred_probe_settled(boot);
        long prc = S4(142, 0xfee1deadL, 672274793L, 0x4321fedcL, 0L);
        stop(3, "guest-power" "off-returned", prc);
    }
}

__asm__(".global _start\n"
        ".type _start,%function\n"
        "_start:\n"
        "mov x29,xzr\n"
        "mov x30,xzr\n"
        "ldr x0,[sp]\n"
        "add x1,sp,#8\n"
        "bl init_main\n"
        "mov x8,#93\n"
        "svc #0\n");
