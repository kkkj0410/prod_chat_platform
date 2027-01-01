package kr.co.fitview.api.app.global.redis.enums

import java.time.LocalDate

enum class RedisKey(val prefix: String) {
    MEMBER_LOCAL("member:%d:local"),
    MEMBER_LOCAL_CURSOR("member:%d:local_cursor"),
    ACTIVE_MEMBER("stat:active_member:%s"),
    API_STAT("stat:api:%s"),
    ;

    fun key(memberId: Long, seed: Long): String = String.format(prefix, memberId) + ":$seed"
    fun key(date: LocalDate): String = String.format(prefix, date.toString())
}
