package kr.co.fitview.api.app.global.redis.service

import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.global.redis.enums.RedisKey
import org.springframework.data.redis.core.RedisTemplate
import org.springframework.data.redis.core.StringRedisTemplate
import org.springframework.stereotype.Service
import java.time.Duration
import java.time.LocalDate
import java.time.LocalDateTime

@Service
class RedisService(
    private val redisClient : RedisClient
) {

    fun setKey(key : String, value : String, minute : Long) {
        redisClient.set(
            key = key,
            value = value,
            minute = minute
        )
    }

    fun setIfAbsentKey(key: String, value: String, minute: Long): Boolean {
        return redisClient.setIfAbsent(
            key = key,
            value = value,
            minute = minute
        )
    }

    fun getKey(key : String) : String?{
        return redisClient.get(key)
    }

    fun deleteKey(key : String){
        return redisClient.delete(key)
    }

    fun getMemberLocalKey(memberId: Long, seed: Long): Long? {
        return getKey(RedisKey.MEMBER_LOCAL.key(memberId, seed))?.toLongOrNull()
    }

    fun setMemberLocalKey(memberId: Long, randomMemberId : Long, seed: Long) {
        this.setKey(
            key = RedisKey.MEMBER_LOCAL.key(memberId, seed),
            value = randomMemberId.toString(),
            minute = 30
        )
    }

    fun getMemberLocalCursor(memberId: Long, seed: Long, searchKey: String, page: Int): List<Long>? {
        val value = getKey(getMemberLocalCursorKey(memberId, seed, searchKey, page)) ?: return null
        val previousMemberIds = value.split(",").map { it.toLongOrNull() ?: return null }

        return previousMemberIds
    }

    fun setMemberLocalCursor(memberId: Long, seed: Long, searchKey: String, page: Int, previousMemberIds: List<Long>) {
        this.setKey(
            key = getMemberLocalCursorKey(memberId, seed, searchKey, page),
            value = previousMemberIds.joinToString(","),
            minute = 30
        )
    }

    private fun getMemberLocalCursorKey(memberId: Long, seed: Long, searchKey: String, page: Int): String =
        RedisKey.MEMBER_LOCAL_CURSOR.key(memberId, seed) + ":$searchKey:$page"

    fun saveActiveMemberStat(statDate: LocalDate, memberId: Long, now: LocalDateTime) {
        redisClient.hSet(
            key = RedisKey.ACTIVE_MEMBER.key(statDate),
            hashKey = memberId.toString(),
            value = now.toString(),
            ttlDays = 2
        )
    }

    fun getActiveMembers(statDate: LocalDate): Map<Long, LocalDateTime> {
        val key = RedisKey.ACTIVE_MEMBER.key(statDate)
        return redisClient.hGetAll(key).mapNotNull { (memberIdStr, lastActiveAtStr) ->
            val memberId = memberIdStr.toLongOrNull() ?: return@mapNotNull null
            val lastActiveAt = runCatching { LocalDateTime.parse(lastActiveAtStr) }.getOrNull() ?: return@mapNotNull null
            memberId to lastActiveAt
        }.toMap()
    }

    fun increaseApiStat(statDate: LocalDate, method: ApiStatMethod, path: String, delta: Long = 1L) {
        redisClient.hIncrBy(
            key = RedisKey.API_STAT.key(statDate),
            hashKey = "${method.name}:$path",
            delta = delta,
            ttlDays = 2
        )
    }

    fun getApiStats(statDate: LocalDate): Map<String, Long> {
        val key = RedisKey.API_STAT.key(statDate)
        return redisClient.hGetAll(key).mapNotNull { (field, countStr) ->
            val count = countStr.toLongOrNull() ?: return@mapNotNull null
            field to count
        }.toMap()
    }

}
