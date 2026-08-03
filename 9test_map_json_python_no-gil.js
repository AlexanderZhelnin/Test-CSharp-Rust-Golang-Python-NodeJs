
import http from "k6/http";

export const options = {
    insecureSkipTLSVerify: true,
    noConnectionReuse: false,
    vus: 100,
    duration: '20s'
};

export default () =>
{
    http.get('http://localhost:3005/mapJSON?x=0&y=0');
};
