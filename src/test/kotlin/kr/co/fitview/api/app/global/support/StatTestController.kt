package kr.co.fitview.api.app.global.support

import org.springframework.http.HttpStatus
import org.springframework.web.bind.annotation.GetMapping
import org.springframework.web.bind.annotation.RestController
import org.springframework.web.server.ResponseStatusException

@RestController
class StatTestController {
    @GetMapping("/api/v1/stat-test/success")
    fun success(): String = "ok"

    @GetMapping("/api/v1/stat-test/fail")
    fun fail(): String = throw ResponseStatusException(HttpStatus.BAD_REQUEST, "실패")

    @GetMapping("/stat-test/non-api")
    fun nonApi(): String = "ok"
}