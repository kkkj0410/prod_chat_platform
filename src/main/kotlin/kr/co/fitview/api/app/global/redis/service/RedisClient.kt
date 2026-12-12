package kr.co.fitview.api.app.global.redis.service

import com.fasterxml.jackson.databind.ObjectMapper
import kr.co.fitview.api.app.global.stomp.dto.request.*
import kr.co.fitview.api.app.global.stomp.service.StompPublishService
import org.springframework.beans.factory.annotation.Qualifier
import org.springframework.data.redis.connection.Message
import org.springframework.data.redis.connection.MessageListener
import org.springframework.data.redis.core.StringRedisTemplate
import org.springframework.stereotype.Component
import java.time.Duration

@Component
class RedisClient(
    @Qualifier("chatPubSub")
    private val redisTemplate: StringRedisTemplate,
) {

    fun set(key: String, value: String, minute: Long) {
        redisTemplate.opsForValue().set(key, value, Duration.ofMinutes(minute))
        redisTemplate.expire(key, Duration.ofMinutes(minute))
    }

    fun setIfAbsent(key: String, value: String, minute: Long): Boolean {
        return redisTemplate.opsForValue().setIfAbsent(key, value, Duration.ofMinutes(minute)) == true
    }

    fun get(key: String): String? {
        return redisTemplate.opsForValue().get(key)
    }

    fun delete(key: String) {
        redisTemplate.delete(key)
    }

    fun convertAndSend(channel : String, message : Any){
        redisTemplate.convertAndSend(channel, message)
    }

    fun hSet(key: String, hashKey: String, value: String, ttlDays: Long = 2) {
        redisTemplate.opsForHash<String, String>().put(key, hashKey, value)
        redisTemplate.expire(key, Duration.ofDays(ttlDays))
    }

    fun hIncrBy(key: String, hashKey: String, delta: Long = 1L, ttlDays: Long = 2): Long {
        val result = redisTemplate.opsForHash<String, String>().increment(key, hashKey, delta)
        redisTemplate.expire(key, Duration.ofDays(ttlDays))
        return result
    }

    fun hGetAll(key: String): Map<String, String> {
        return redisTemplate.opsForHash<String, String>().entries(key)
    }

}