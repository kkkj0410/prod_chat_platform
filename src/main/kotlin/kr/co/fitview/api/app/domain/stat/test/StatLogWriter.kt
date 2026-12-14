package kr.co.fitview.api.app.domain.stat.test

import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import org.slf4j.LoggerFactory
import org.springframework.scheduling.annotation.Async
import org.springframework.stereotype.Component
import java.time.LocalDateTime

@Component
class StatLogWriter(
    private val apiStatLogRepository: ApiStatLogRepository,
    private val activeMemberLogRepository: ActiveMemberLogRepository
) {
    private val log = LoggerFactory.getLogger(javaClass)

    @Async("statLogExecutor")
    fun write(path: String, method: ApiStatMethod?, memberId: Long?, now: LocalDateTime) {
        // save()가 각각의 트랜잭션이라 한쪽이 실패해도 다른 쪽은 저장된다
        if (memberId != null) {
            runCatching {
                activeMemberLogRepository.save(ActiveMemberLog(now.toLocalDate(), memberId, now))
            }.onFailure { log.warn("active member log 저장 실패. memberId={}", memberId, it) }
        }

        if (method != null) {
            runCatching {
                apiStatLogRepository.save(ApiStatLog(now.toLocalDate(), method, path, now))
            }.onFailure { log.warn("api stat log 저장 실패. {} {}", method, path, it) }
        }
    }
}