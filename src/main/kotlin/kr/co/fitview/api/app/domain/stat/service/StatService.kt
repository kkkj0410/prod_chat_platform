package kr.co.fitview.api.app.domain.stat.service

import kr.co.fitview.api.app.domain.stat.entity.enums.ApiStatMethod
import kr.co.fitview.api.app.domain.stat.test.StatLogWriter
import kr.co.fitview.api.app.global.time.Time
import kr.co.fitview.api.app.global.util.SecurityUtil
import org.slf4j.LoggerFactory
import org.springframework.stereotype.Service
import org.springframework.transaction.annotation.Propagation
import org.springframework.transaction.annotation.Transactional
import org.springframework.web.context.request.RequestContextHolder
import org.springframework.web.context.request.ServletRequestAttributes

@Service
@Transactional
class StatService(
    private val apiStatService: ApiStatService,
    private val activeMemberStatService: ActiveMemberStatService,
    private val securityUtil: SecurityUtil,
    private val statLogWriter: StatLogWriter,
    private val time : Time
) {

    fun record(path: String, rawMethod: String) {
        // SecurityContext와 시각은 요청 스레드에서 확정한 뒤 비동기로 넘긴다
        statLogWriter.write(
            path = path,
            method = runCatching { ApiStatMethod.valueOf(rawMethod.uppercase()) }.getOrNull(),
            memberId = securityUtil.getMemberIdOrNull(),
            now = time.nowLocalDateTime
        )
    }

//    @Transactional(propagation = Propagation.NOT_SUPPORTED)
//    fun record(path: String, rawMethod: String) {
//        increaseMemberUsage()
//        increaseApiUsage(path, rawMethod)
//    }

    private fun increaseMemberUsage() {
        val memberId = securityUtil.getMemberIdOrNull() ?: return
        activeMemberStatService.saveActiveMemberStat(memberId)
    }

    private fun increaseApiUsage(path: String, rawMethod: String) {
        val method = toApiStatMethod(rawMethod) ?: return
        apiStatService.increaseApiStat(path = path, method = method)
    }

    private fun toApiStatMethod(method: String): ApiStatMethod? =
        runCatching { ApiStatMethod.valueOf(method.uppercase()) }.getOrNull()
}


