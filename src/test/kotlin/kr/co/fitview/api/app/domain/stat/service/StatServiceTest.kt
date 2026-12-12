package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.IntegrationTestSupport
import kr.co.fitview.api.app.domain.member.entity.Member
import kr.co.fitview.api.app.domain.member.repository.MemberRepository
import kr.co.fitview.api.app.global.entity.Role
import kr.co.fitview.api.app.global.redis.enums.RedisKey
import kr.co.fitview.api.app.global.security.UserPrincipal
import kr.co.fitview.api.app.global.time.Time
import org.junit.jupiter.api.AfterEach
import org.junit.jupiter.api.DisplayName
import org.junit.jupiter.api.Test
import org.mockito.kotlin.any
import org.mockito.kotlin.never
import org.mockito.kotlin.then
import org.springframework.beans.factory.annotation.Autowired
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken
import org.springframework.security.core.context.SecurityContextHolder

class StatServiceTest @Autowired constructor(
    private val statService: StatService,
    private val memberRepository: MemberRepository,
    private val time: Time
) : IntegrationTestSupport() {

    @AfterEach
    fun tearDown() {
        SecurityContextHolder.clearContext()
    }

    private fun setMemberFromSecurity(memberId: Long) {
        val userPrincipal = UserPrincipal(memberId, Role.USER)
        val authentication = UsernamePasswordAuthenticationToken(userPrincipal, null, userPrincipal.authorities)
        SecurityContextHolder.getContext().authentication = authentication
    }

    private fun createMember(): Member =
        memberRepository.save(
            Member(
                email = "email",
                password = "password",
                role = Role.USER,
            )
        )

    @DisplayName("로그인한 회원의 요청이면 활성 회원 통계와 API 통계를 모두 규격대로 Redis에 기록한다.")
    @Test
    fun recordWithLoginMember() {
        // given
        val member = createMember()
        setMemberFromSecurity(member.id!!)

        // when
        statService.record("/api/v1/members/me", "GET")

        // then
        then(redisClient).should().hSet(
            key = RedisKey.ACTIVE_MEMBER.key(time.nowLocalDate),
            hashKey = member.id!!.toString(),
            value = time.nowLocalDateTime.toString(),
            ttlDays = 2L
        )

        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:/api/v1/members/me",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("비로그인 요청이면 활성 회원 통계는 Redis에 기록하지 않고 API 통계만 규격대로 기록한다.")
    @Test
    fun recordWithoutLoginMember() {
        // when
        statService.record("/api/v1/products", "GET")

        // then
        then(redisClient).should(never()).hSet(any(), any(), any(), any())

        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:/api/v1/products",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("HTTP 메서드가 소문자여도 대문자로 변환해 규격대로 API 통계를 Redis에 기록한다.")
    @Test
    fun recordWithLowercaseMethod() {
        // when
        statService.record("/api/v1/products", "get")

        // then
        then(redisClient).should().hIncrBy(
            key = RedisKey.API_STAT.key(time.nowLocalDate),
            hashKey = "GET:/api/v1/products",
            delta = 1L,
            ttlDays = 2L
        )
    }

    @DisplayName("지원하지 않는 HTTP 메서드면 API 통계는 Redis에 기록하지 않고 활성 회원 통계만 기록한다.")
    @Test
    fun notRecordApiStatWithUnsupportedMethod() {
        // given
        val member = createMember()
        setMemberFromSecurity(member.id!!)

        // when
        statService.record("/api/v1/products", "INVALID")

        // then
        then(redisClient).should().hSet(
            key = RedisKey.ACTIVE_MEMBER.key(time.nowLocalDate),
            hashKey = member.id!!.toString(),
            value = time.nowLocalDateTime.toString(),
            ttlDays = 2L
        )

        then(redisClient).should(never()).hIncrBy(any(), any(), any(), any())
    }
}
